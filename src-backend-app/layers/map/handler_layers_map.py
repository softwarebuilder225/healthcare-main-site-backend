import logging
import mapbox_vector_tile
import json
import os
from shapely                    import wkb
from fastapi                    import Depends, Path, HTTPException, Query, Response
from typing                     import List, Dict, Any, Optional, Tuple, Union
from pydantic                   import BaseModel, Field, field_validator
from shapely.geometry           import mapping
import time
from sqlalchemy                 import select, and_, text, MetaData, Table
from sqlalchemy.engine          import Engine
from common.db.dependencies             import DBSession
from common.cache.redis_dependencies    import RedisSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.map_layers import LayerList
import concurrent.futures
import asyncio


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Cache TTL in seconds (1 hour, same as original but you can adjust)
CACHE_TTL = 3600

# Create a single shared thread pool at module level (same as map_site_list)
MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)  # Optimal for I/O bound tasks
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

##############################################################################
# Request Model
##############################################################################

class LayerMapRequest(BaseModel):
    """Request model for layer map tiles"""
    layer_id: str = Field(..., description="Layer table name (mandatory)")
    l1_id: Optional[str] = Field(None, description="L1 column name (optional)")
    l1_v_value: Optional[Union[str, int, float]] = Field(None, description="L1 filter value (optional)")
    l2_id: Optional[str] = Field(None, description="L2 column name (optional)")
    l2_v_value: Optional[Union[str, int, float]] = Field(None, description="L2 filter value (optional)")
    l3_id: Optional[str] = Field(None, description="L3 column name (optional)")
    l3_v_value: Optional[Union[str, int, float]] = Field(None, description="L3 filter value (optional)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "layer_id": "us_county_disease_claims_icd10_layer",
                "l1_id": "claim_year",
                "l1_v_value": "2024",
                "l2_id": "icd10_code",
                "l2_v_value": "C180"
            }
        }
    }

##############################################################################
# Type conversion utility
##############################################################################

def convert_value_to_appropriate_type(value: Union[str, int, float], column_name: str) -> Union[str, int, float]:
    """Convert value to appropriate type based on common column patterns"""
    if value is None:
        return value
    
    # Common integer column patterns
    integer_patterns = [
        'year', 'claim_year', 'agegrp', 'age_group', 'age', 'count', 'total', 
        'id', '_id', 'fips', 'state', 'county', 'claims', 'patients',
        'category', 'code_num', 'pop', 'male', 'female'
    ]
    
    # Common float column patterns  
    float_patterns = [
        'latitude', 'longitude', 'lat', 'lon', 'rate', 'percentage', 'pct',
        'ratio', 'score', 'value_num', 'amount', 'price', 'cost'
    ]
    
    column_lower = column_name.lower()
    
    # Check if it's likely an integer column
    if any(pattern in column_lower for pattern in integer_patterns):
        try:
            # If it's already an int, return as-is
            if isinstance(value, int):
                return value
            # Try to convert to int
            return int(float(str(value)))  # Convert via float first to handle "2024.0"
        except (ValueError, TypeError):
            logger.warning(f"Could not convert {value} to integer for column {column_name}")
            return str(value)
    
    # Check if it's likely a float column
    elif any(pattern in column_lower for pattern in float_patterns):
        try:
            # If it's already a float, return as-is
            if isinstance(value, (int, float)):
                return float(value)
            # Try to convert to float
            return float(str(value))
        except (ValueError, TypeError):
            logger.warning(f"Could not convert {value} to float for column {column_name}")
            return str(value)
    
    # Default to string for text columns (like icd10_code, names, etc.)
    else:
        return str(value)

##############################################################################
# MVT Creation Utility (Using thread pool like map_site_list)
##############################################################################

async def _generate_layer_tile(layer_id: str, records: List[dict]) -> bytes:
    """Generate vector tiles from layer data using shared thread pool for CPU-bound processing"""
    
    def process_record(record):
        properties = record.copy()
        geometry = properties.pop('geometry', None)
        
        if not geometry:
            return None
        try:
            if hasattr(geometry, 'data'):
                # Extract the raw WKB data
                wkb_data = geometry.data
            else:
                wkb_data = geometry
                
            shapely_geom = wkb.loads(wkb_data)
            return {
                "geometry": mapping(shapely_geom),
                "properties": properties,
            }
        except Exception as e:
            logger.warning(f"Geometry mapping failed: {e}")
            return None

    # Use the shared thread pool (same pattern as map_site_list)
    features_or_none = list(THREAD_POOL.map(process_record, records))
    
    # Filter out None values
    features = [f for f in features_or_none if f is not None]
    
    # Create the tile using the same pattern as map_site_list
    tile_data = mapbox_vector_tile.encode(
        {
            "name": layer_id,
            "features": features
        },
        default_options={"extents": 4096}
    )
    
    return tile_data

##############################################################################
# Cache Key Generation (Same pattern as map_site_list)
##############################################################################

def _generate_cache_key(layer_id: str, filters: Optional[Dict[str, Any]]) -> str:
    """Generate a unique cache key based on layer and filters (same pattern as map_site_list)"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Use same pattern as map_site_list
    key_data = f"layer_tile:{layer_id}:{filters_str}"
    return key_data

##############################################################################
# Dynamic Layer Data Fetcher
##############################################################################

async def fetch_layer_data(session: DBSession, request: LayerMapRequest) -> List[Dict[str, Any]]:
    """
    Dynamically fetch layer data based on the layer_id and filter parameters.
    """
    try:
        map_properties = await session.execute(select(
            LayerList.map_properties).where(
                LayerList.layer_id == request.layer_id, 
                LayerList.l1_v_value == request.l1_v_value,
                LayerList.l2_v_value == request.l2_v_value
            )
        )
        map_properties = map_properties.scalar_one_or_none()

        columns = ",".join(map_properties)
        print("These are the columns: ", columns)

        # Build the query dynamically
        schema = 'map_layers'
        table_name = request.layer_id
        
        # Start building the SELECT query
        query_parts = [f"SELECT {columns} FROM {schema}.{table_name}"]
        
        # Build WHERE conditions
        where_conditions = []
        params = {}
        
        # Add L1 filter if provided
        if request.l1_id and request.l1_v_value is not None:
            where_conditions.append(f"{request.l1_id} = :l1_value")
            # Convert to appropriate type based on column name
            params['l1_value'] = convert_value_to_appropriate_type(request.l1_v_value, request.l1_id)
            
        # Add L2 filter if provided  
        if request.l2_id and request.l2_v_value is not None:
            where_conditions.append(f"{request.l2_id} = :l2_value")
            # Convert to appropriate type based on column name
            params['l2_value'] = convert_value_to_appropriate_type(request.l2_v_value, request.l2_id)
            
        # Add L3 filter if provided
        if request.l3_id and request.l3_v_value is not None:
            where_conditions.append(f"{request.l3_id} = :l3_value")
            # Convert to appropriate type based on column name
            params['l3_value'] = convert_value_to_appropriate_type(request.l3_v_value, request.l3_id)
        
        # Combine query parts
        if where_conditions:
            query_parts.append("WHERE " + " AND ".join(where_conditions))
            
        # Limit results for performance
        query_parts.append("LIMIT 10000")
        
        final_query = " ".join(query_parts)
        
        logger.info(f"Executing query: {final_query} with params: {params}")
        
        start_time = time.time()
        result = await session.execute(text(final_query), params)
        rows = result.mappings().all()
        
        logger.info(f"Fetched {len(rows)} records for layer {table_name} in {time.time() - start_time:.2f} seconds")
        
        return [dict(row) for row in rows]
        
    except Exception as e:
        logger.error(f"Error fetching layer data: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching layer data: {str(e)}")

##############################################################################
# Layer Validation
##############################################################################

async def validate_layer_access(request: LayerMapRequest, db: DBSession) -> bool:
    """
    Validate that the layer_id exists in the LayerList table and is active.
    """
    try:
        stmt = select(LayerList).where(
            LayerList.layer_id == request.layer_id,
            LayerList.is_active == True
            )
        if getattr(request, 'l1_v_value', None) is not None:
            stmt = stmt.where(LayerList.l1_v_value == request.l1_v_value)
        if getattr(request, 'l2_v_value', None) is not None:
            stmt = stmt.where(LayerList.l2_v_value == request.l2_v_value)
        if getattr(request, 'l3_v_value', None) is not None:
            stmt = stmt.where(LayerList.l3_v_value == request.l3_v_value)

        result = await db.execute(stmt)
        layer = result.scalar_one_or_none()
        return layer is not None
    except Exception as e:
        logger.error(f"Error validating layer access: {str(e)}")
        return False

##############################################################################
# Main Cache Handler (Using map_site_list pattern)
##############################################################################

async def _get_cached_layer_data(request: LayerMapRequest, db: DBSession, redis: RedisSession) -> Tuple[bytes, bool]:
    """Get layer tile from Redis cache or generate it if not cached (same pattern as map_site_list)"""
    
    # Convert request to filters dict for caching
    filters = {
        k: v for k, v in {
            'l1_id': request.l1_id,
            'l1_v_value': request.l1_v_value,
            'l2_id': request.l2_id,
            'l2_v_value': request.l2_v_value,
            'l3_id': request.l3_id,
            'l3_v_value': request.l3_v_value
        }.items() if v is not None
    }
    
    logger.info(f"Getting layer tile for {request.layer_id} with filters={filters}")
    
    # Generate cache key
    cache_key = _generate_cache_key(request.layer_id, filters)
    
    # Check if the data is in Redis cache
    is_cache_hit = False
    tile_data = None
    
    # Try to get from cache first
    try:
        cached_data = await redis.get(cache_key)
        if cached_data:
            # Deserialize the cached data (same pattern as map_site_list)
            cached_dict = json.loads(cached_data)
            
            # Decode from base64 (same as map_site_list MVT handling)
            import base64
            tile_data = base64.b64decode(cached_dict.get('data'))
            
            logger.info(f"Cache hit for layer {request.layer_id}")
            is_cache_hit = True
        else:
            logger.info(f"Cache miss for layer {request.layer_id}")
    except Exception as e:
        logger.warning(f"Redis cache unavailable, falling back to direct generation: {str(e)}")
    
    # If not in cache or Redis unavailable, generate the data
    if not is_cache_hit:
        try:
            # Fetch the layer data
            records = await fetch_layer_data(db, request)
            
            if not records:
                logger.warning(f"No data found for layer {request.layer_id} with given filters")
                return None, False
                
            # Generate the tile
            tile_data = await _generate_layer_tile(request.layer_id, records)
            
            # Store in Redis cache with expiry time (same pattern as map_site_list)
            try:
                import base64
                cache_value = {
                    'data': base64.b64encode(tile_data).decode('utf-8')
                }
                    
                await redis.setex(
                    cache_key,
                    CACHE_TTL,
                    json.dumps(cache_value)
                )
                logger.info(f"Stored layer tile in cache: {cache_key}")
            except Exception as e:
                logger.warning(f"Could not store layer tile in Redis cache: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error generating layer tile: {str(e)}", exc_info=True)
            raise
    
    return tile_data, is_cache_hit

##############################################################################
# Main Handler
##############################################################################

async def handler(payload: Dict[str, Any], session: DBSession, redis: RedisSession):
    """
    Generic handler for any layer map tiles based on layer_id and level filters.
    Uses the same caching pattern as map_site_list.
    """
    try:
        start_time = time.time()
        
        # Parse the request
        request = LayerMapRequest(**payload)
        
        # Validate layer access
        if not await validate_layer_access(request, session):
            raise HTTPException(
                status_code=404, 
                detail=f"Layer '{request.layer_id}' not found or not active"
            )
        
        # Get the tile data from cache or generate it
        tile_data, is_cache_hit = await _get_cached_layer_data(request, session, redis)
        
        if not tile_data:
            raise HTTPException(
                status_code=404, 
                detail="No data found for the given layer and filter parameters"
            )
        
        # Set response headers (same pattern as map_site_list)
        response_headers = {
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "X-Layer-Id": request.layer_id
        }
        
        # Add filters as headers if possible (same pattern as map_site_list)
        try:
            filters_dict = {
                k: v for k, v in {
                    'l1_id': request.l1_id,
                    'l1_v_value': request.l1_v_value,
                    'l2_id': request.l2_id, 
                    'l2_v_value': request.l2_v_value,
                    'l3_id': request.l3_id,
                    'l3_v_value': request.l3_v_value
                }.items() if v is not None
            }
            filters_json = json.dumps(filters_dict)
            
            if len(filters_json) < 4000:  # Same limit as map_site_list
                response_headers["X-Filters"] = filters_json
        except:
            pass
        
        # Log timing (same pattern as map_site_list)
        if is_cache_hit:
            logger.info(f"Returning cached tile for layer {request.layer_id} in {int((time.time() - start_time) * 1000)} ms")
        else:
            logger.info(f"Generated new tile for layer {request.layer_id} in {time.time() - start_time:.2f} seconds")
        
        # Return the tile data as a response
        return Response(
            content=tile_data,
            media_type="application/x-protobuf",
            headers=response_headers
        )
            
    except HTTPException:
        # Re-raise HTTP exceptions (they have proper status codes)
        raise
    except ValueError as e:
        logger.error(f"Validation error generating layer tile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Invalid parameters for layer tile: {str(e)}",
            data=None
        )
    except Exception as e:
        # For unexpected errors, log and return StandardResponse (same pattern as map_site_list)
        logger.error(f"Error generating layer tile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Error generating layer tile",
            data=None
        )

##############################################################################
# Main Test Entrypoint
##############################################################################

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with disease claims layer
    result1 = test_handler(handler, {
        "layer_id": "us_county_disease_claims_icd10_layer", 
        "l1_id": "claim_year",
        "l1_v_value": "2025",
        "l2_id": "icd10_code", 
        "l2_v_value": "C180"
    }, stage='dev')
    print("Disease claims result:", result1)
    
    # # Test with demographics layer
    # result2 = test_handler(handler, {
    #     "layer_id": "us_county_demographics_layer",
    #     "l1_id": "year",
    #     "l1_v_value": "2024", 
    # }, stage='dev')
    # print("Demographics result:", result2)
