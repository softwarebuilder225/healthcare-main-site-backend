import logging
import mapbox_vector_tile
import json
import os
from shapely                    import wkb
from fastapi                    import Depends, Path, HTTPException, Query, Response
from typing                     import List, Dict, Any, Optional, Tuple
from pydantic                   import BaseModel, Field
from shapely.geometry           import mapping
import time
from sqlalchemy                 import select, and_, text, MetaData, Table
from sqlalchemy.engine          import Engine
from common.db.dependencies             import DBSession
from common.cache.redis_dependencies    import RedisSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.map_layers import LayerList
import concurrent.futures


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)  # Optimal for I/O bound tasks
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

##############################################################################
# Request Model
##############################################################################

class LayerMapRequest(BaseModel):
    """Request model for layer map tiles"""
    layer_id: str = Field(..., description="Layer table name (mandatory)")
    l1_id: Optional[str] = Field(None, description="L1 column name (optional)")
    l1_v_value: Optional[str] = Field(None, description="L1 filter value (optional)")
    l2_id: Optional[str] = Field(None, description="L2 column name (optional)")
    l2_v_value: Optional[str] = Field(None, description="L2 filter value (optional)")
    l3_id: Optional[str] = Field(None, description="L3 column name (optional)")
    l3_v_value: Optional[str] = Field(None, description="L3 filter value (optional)")
    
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
# MVT Creation Utility
##############################################################################

def create_mvtile(records: List[dict], layer: str) -> bytes:
    logger.info(f"Creating MVT for {len(records)} records")

    def process_data(record):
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

    features = [f for f in THREAD_POOL.map(process_data, records) if f]
    tile = mapbox_vector_tile.encode({"name": layer, "features": features})
    return tile

##############################################################################
# Cache Key Generation Utility
##############################################################################

def _generate_layer_cache_key(layer: str, params: Dict[str, Any]) -> str:
    """Generate a unique cache key for a layer based on its name and parameters."""
    params_str = json.dumps(params, sort_keys=True) if params else ""
    key_data = f"layer:{layer}:{params_str}"
    return key_data

##############################################################################
# Dynamic Layer Data Fetcher
##############################################################################

async def fetch_layer_data(session: DBSession, request: LayerMapRequest) -> List[Dict[str, Any]]:
    """
    Dynamically fetch layer data based on the layer_id and filter parameters.
    """
    try:
        # Build the query dynamically
        schema = 'map_layers'
        table_name = request.layer_id
        
        # Start building the SELECT query
        query_parts = [f"SELECT * FROM {schema}.{table_name}"]
        
        # Build WHERE conditions
        where_conditions = []
        params = {}
        
        # Add L1 filter if provided
        if request.l1_id and request.l1_v_value:
            where_conditions.append(f"{request.l1_id} = :l1_value")
            params['l1_value'] = request.l1_v_value
            
        # Add L2 filter if provided  
        if request.l2_id and request.l2_v_value:
            where_conditions.append(f"{request.l2_id} = :l2_value")
            params['l2_value'] = request.l2_v_value
            
        # Add L3 filter if provided
        if request.l3_id and request.l3_v_value:
            where_conditions.append(f"{request.l3_id} = :l3_value")
            params['l3_value'] = request.l3_v_value
        
        # Combine query parts
        if where_conditions:
            query_parts.append("WHERE " + " AND ".join(where_conditions))
            
        # Limit results for performance (optional, can be removed if needed)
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
# Layer Tile Cache Handler
##############################################################################

async def _get_cached_layer_tile(
    request: LayerMapRequest,
    db: DBSession,
    redis: RedisSession,
    cache_ttl: int = 3600
) -> Tuple[bytes, bool]:

    cache_params = {
        'layer_id': request.layer_id,
        'l1_id': request.l1_id,
        'l1_v_value': request.l1_v_value,
        'l2_id': request.l2_id,
        'l2_v_value': request.l2_v_value,
        'l3_id': request.l3_id,
        'l3_v_value': request.l3_v_value
    }
    
    logger.info(f"Getting layer tile for {request.layer_id} with params={cache_params}")

    cache_key = _generate_layer_cache_key(request.layer_id, cache_params)
    is_cache_hit = False
    tile_data = None

    try:
        cached_data = await redis.get(cache_key)
        if cached_data:
            import base64
            cached_dict = json.loads(cached_data)
            tile_data = base64.b64decode(cached_dict.get('tile_data'))
            is_cache_hit = True
            logger.info(f"Cache hit for layer {request.layer_id}")
        else:
            logger.info(f"Cache miss for layer {request.layer_id}")
    except Exception as e:
        logger.warning(f"Redis cache unavailable, falling back to direct generation: {str(e)}")

    if not is_cache_hit:
        try:
            # Fetch data for the layer using the dynamic function
            data = await fetch_layer_data(db, request)
            
            if not data:
                logger.warning(f"No data found for layer {request.layer_id} with given filters")
                return None, False
                
            tile_data = create_mvtile(data, request.layer_id)
            
            try:
                import base64
                cache_value = {
                    'tile_data': base64.b64encode(tile_data).decode('utf-8'),
                }
                await redis.setex(
                    cache_key,
                    cache_ttl,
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
# Layer Validation
##############################################################################

async def validate_layer_access(layer_id: str, db: DBSession) -> bool:
    """
    Validate that the layer_id exists in the LayerList table and is active.
    """
    try:
        result = await db.execute(
            select(LayerList).where(
                and_(
                    LayerList.layer_id == layer_id,
                    LayerList.is_active == True
                )
            )
        )
        layer = result.scalar_one_or_none()
        return layer is not None
    except Exception as e:
        logger.error(f"Error validating layer access: {str(e)}")
        return False

##############################################################################
# Main Handler
##############################################################################

async def handler(payload: Dict[str, Any], session: DBSession, redis: RedisSession) -> Response:
    """
    Generic handler for any layer map tiles based on layer_id and level filters.
    """
    try:
        start_time = time.time()
        
        # Parse the request
        request = LayerMapRequest(**payload)
        
        # Validate layer access
        if not await validate_layer_access(request.layer_id, session):
            raise HTTPException(
                status_code=404, 
                detail=f"Layer '{request.layer_id}' not found or not active"
            )
        
        # Get the tile data (cached or fresh)
        tile_data, is_cache_hit = await _get_cached_layer_tile(request, session, redis)
        
        if not tile_data:
            raise HTTPException(
                status_code=404, 
                detail="No data found for the given layer and filter parameters"
            )
        
        # For successful vector tile generation, return binary data with appropriate headers
        response_headers = {
            "Content-Type": "application/x-protobuf",
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "X-Layer-Id": request.layer_id,
            "X-Filters": json.dumps({
                k: v for k, v in {
                    'l1_id': request.l1_id,
                    'l1_v_value': request.l1_v_value,
                    'l2_id': request.l2_id, 
                    'l2_v_value': request.l2_v_value,
                    'l3_id': request.l3_id,
                    'l3_v_value': request.l3_v_value
                }.items() if v is not None
            })
        }
        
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
    except Exception as e:
        # For unexpected errors, log and return 500
        logger.error(f"Unexpected error generating tile: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error generating map tile")

##############################################################################
# Main Test Entrypoint
##############################################################################

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test with disease claims layer
    result1 = test_handler(handler, {
        "layer_id": "us_county_disease_claims_icd10_layer", 
        "l1_id": "claim_year",
        "l1_v_value": 2024,
        "l2_id": "icd10_code", 
        "l2_v_value": "C180"
    }, stage='dev')
    print("Disease claims result:", result1)
    
    # # Test with demographics layer
    # result2 = test_handler(handler, {
    #     "layer_id": "us_county_demographics_layer",
    #     "l1_id": "year",
    #     "l1_v_value": "2024", 
    #     "l2_id": "agegrp",
    #     "l2_v_value": "0"
    # }, stage='dev')
    # print("Demographics result:", result2)
