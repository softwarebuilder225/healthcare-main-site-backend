import logging
import json
import os
import base64
import gzip
import asyncio
from shapely import wkb
from fastapi import HTTPException, Response
from typing import List, Dict, Any, Optional, Tuple, Union
from pydantic import BaseModel, Field
from shapely.geometry import mapping
import time
from sqlalchemy import select, text
from common.db.dependencies import DBSession
from common.cache.redis_dependencies import RedisSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.operations.map_layers import LayerList
import concurrent.futures


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Cache TTL in seconds (50 hours)
CACHE_TTL = 180000

# Cache operation timeout in seconds
CACHE_TIMEOUT = 30

# Create a single shared thread pool at module level
MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

##############################################################################
# Compression utilities for Redis cache
##############################################################################

def compress_json_data(data: dict) -> bytes:
    """Compress JSON data using gzip for Redis storage"""
    json_str = json.dumps(data, separators=(',', ':'))  # Compact JSON
    return gzip.compress(json_str.encode('utf-8'))

def decompress_json_data(compressed_data: bytes) -> dict:
    """Decompress gzip data back to JSON dict"""
    json_str = gzip.decompress(compressed_data).decode('utf-8')
    return json.loads(json_str)

##############################################################################
# Request Model
##############################################################################

class LayerMapRequest(BaseModel):
    """Request model for layer map tiles"""
    layer_id: int = Field(..., description="Layer ID (mandatory)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "layer_id": 890,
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
# GeoJSON Creation Utility
##############################################################################

async def _generate_layer_geojson(layer_id: int, records: List[dict]) -> dict:
    """Generate GeoJSON from layer data using shared thread pool for CPU-bound processing"""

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
            
            # Filter out None values from properties but preserve empty strings, 0, False, etc.
            filtered_properties = {k: v for k, v in properties.items() if v is not None}
            
            return {
                "type": "Feature",
                "geometry": mapping(shapely_geom),
                "properties": filtered_properties,
            }
        except Exception as e:
            logger.warning(f"Geometry mapping failed: {e}")
            return None

    # Use the shared thread pool
    features_or_none = list(THREAD_POOL.map(process_record, records))
    
    # Filter out None values
    features = [f for f in features_or_none if f is not None]

    # Create GeoJSON FeatureCollection
    geojson = {
        "type": "FeatureCollection",
        "features": features
    }

    return geojson

##############################################################################
# Cache Key Generation
##############################################################################

def _generate_cache_key(layer_identifier: str, filters: Optional[Dict[str, Any]]) -> str:
    """Generate a unique cache key based on layer identifier and filters"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Use different prefix for GeoJSON cache
    key_data = f"layer_geojson:{layer_identifier}:{filters_str}"
    return key_data

##############################################################################
# Layer Validation
##############################################################################

async def validate_layer_access(request: LayerMapRequest, db: DBSession) -> Optional[LayerList]:
    """
    Validate that the layer_id exists in the LayerList table and is active.
    Returns the LayerList object if valid, None otherwise.
    """
    try:
        stmt = select(LayerList).where(
            LayerList.id == request.layer_id,
            LayerList.is_active == True
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()
    except Exception as e:
        logger.error(f"Error validating layer access: {str(e)}")
        return None

##############################################################################
# Dynamic Layer Data Fetcher
##############################################################################

async def fetch_layer_data(session: DBSession, layer_list: LayerList) -> List[Dict[str, Any]]:
    """
    Dynamically fetch layer data based on the layer_id and filter parameters.
    Uses the provided LayerList object to get map_properties.
    """
    try:
        # Get map_properties from the already-fetched LayerList object
        map_properties = layer_list.map_properties
        
        if not map_properties:
            logger.error(f"No map_properties found for layer {layer_list.id}")
            raise HTTPException(status_code=500, detail=f"No map_properties configured for layer {layer_list.id}")

        # Always include geometry column along with map_properties
        columns_list = list(map_properties)
        if 'geometry' not in [col.lower() for col in columns_list]:
            columns_list.append('geometry')
            
        columns = ",".join(columns_list)

        # Build the query dynamically
        schema = 'map_layers'
        table_name = layer_list.layer_table_name
        
        # Start building the SELECT query
        query_parts = [f"SELECT {columns} FROM {schema}.{table_name}"]
        
        # Build WHERE conditions
        where_conditions = []
        params = {}
        
        # Add L1 filter if provided
        if layer_list.l1_id and layer_list.l1_v_value is not None:
            where_conditions.append(f"{layer_list.l1_id} = :l1_value")
            params['l1_value'] = convert_value_to_appropriate_type(layer_list.l1_v_value, layer_list.l1_id)

        # Add L2 filter if provided
        if layer_list.l2_id and layer_list.l2_v_value is not None:
            where_conditions.append(f"{layer_list.l2_id} = :l2_value")
            params['l2_value'] = convert_value_to_appropriate_type(layer_list.l2_v_value, layer_list.l2_id)

        # Add L3 filter if provided
        if layer_list.l3_id and layer_list.l3_v_value is not None:
            where_conditions.append(f"{layer_list.l3_id} = :l3_value")
            params['l3_value'] = convert_value_to_appropriate_type(layer_list.l3_v_value, layer_list.l3_id)
        
        # Combine query parts
        if where_conditions:
            query_parts.append("WHERE " + " AND ".join(where_conditions))
            
        # Limit results for performance
        query_parts.append("LIMIT 10000")
        
        final_query = " ".join(query_parts)
        
        start_time = time.time()
        result = await session.execute(text(final_query), params)
        rows = result.mappings().all()
        
        logger.info(f"Fetched {len(rows)} records for layer {table_name} in {time.time() - start_time:.2f} seconds")
        
        return [dict(row) for row in rows]
        
    except Exception as e:
        logger.error(f"Error fetching layer data: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching layer data: {str(e)}")

##############################################################################
# Main Cache Handler
##############################################################################


async def _get_cached_layer_geojson(layer_list: LayerList, db: DBSession, redis: RedisSession) -> Tuple[dict, bool]:
    """Get layer GeoJSON from Redis cache or generate it if not cached"""

    # Convert request to filters dict for caching
    filters = {
        k: v for k, v in {
            'l1_id': layer_list.l1_id,
            'l1_v_value': layer_list.l1_v_value,
            'l2_id': layer_list.l2_id,
            'l2_v_value': layer_list.l2_v_value,
            'l3_id': layer_list.l3_id,
            'l3_v_value': layer_list.l3_v_value
        }.items() if v is not None
    }

    logger.info(f"Getting layer GeoJSON for {layer_list.id}")
    
    # Generate cache key using layer_id (which is unique, unlike layer_table_name)
    cache_key = _generate_cache_key(str(layer_list.id), filters)
    
    # Check if the data is in Redis cache
    is_cache_hit = False
    geojson_data = None

    # Try to get from cache first
    try:
        cached_data = await asyncio.wait_for(redis.get(cache_key), timeout=CACHE_TIMEOUT)
        if cached_data:
            try:
                # Check if data is compressed (gzip magic number: 0x1f, 0x8b)
                if isinstance(cached_data, bytes) and len(cached_data) >= 2 and cached_data[:2] == b'\x1f\x8b':
                    # Data is compressed
                    geojson_data = decompress_json_data(cached_data)
                elif isinstance(cached_data, bytes):
                    # Data is uncompressed bytes, decode to string first
                    geojson_data = json.loads(cached_data.decode('utf-8'))
                else:
                    # Data is uncompressed string (shouldn't happen with decode_responses=False)
                    geojson_data = json.loads(cached_data)
                
                logger.info(f"Cache hit for layer {layer_list.id}")
                is_cache_hit = True
            except (gzip.BadGzipFile, json.JSONDecodeError, UnicodeDecodeError) as e:
                logger.warning(f"Failed to decompress/parse cached data for layer {layer_list.id}: {e}")
                # Continue to regenerate data
        else:
            logger.info(f"Cache miss for layer {layer_list.id}")
    except asyncio.TimeoutError:
        logger.warning(f"Redis cache read timeout for layer {layer_list.id}")
    except Exception as e:
        logger.warning(f"Redis cache error: {str(e)}")
    
    # If not in cache or Redis unavailable, generate the data
    if not is_cache_hit:
        try:
            # Fetch the layer data using the already-fetched LayerList object
            records = await fetch_layer_data(db, layer_list)
            
            if not records:
                logger.warning(f"No data found for layer {layer_list.id} with given filters")
                return None, False

            # Generate the GeoJSON
            geojson_data = await _generate_layer_geojson(layer_list.id, records)

            # Store in Redis cache with compression and timeout
            try:
                # Compress the data
                compressed_data = compress_json_data(geojson_data)
                
                # Store with timeout to avoid blocking
                await asyncio.wait_for(
                    redis.setex(cache_key, CACHE_TTL, compressed_data),
                    timeout=CACHE_TIMEOUT
                )
            except asyncio.TimeoutError:
                logger.warning(f"Redis cache write timeout for layer {layer_list.id}")
            except Exception as e:
                logger.warning(f"Could not store layer GeoJSON in Redis cache: {str(e)}")
                # Don't raise here - we still have the data to return

        except Exception as e:
            logger.error(
                f"Error generating layer GeoJSON: {str(e)}", exc_info=True)
            raise

    return geojson_data, is_cache_hit

##############################################################################
# Main Handler
##############################################################################


async def handler(request: LayerMapRequest, session: DBSession, redis: RedisSession):
    """
    Generic handler for any layer map data - returns GeoJSON
    """
    try:
        # Validate layer access and get the LayerList object
        layer_list = await validate_layer_access(request, session)
        if not layer_list:
            raise HTTPException(
                status_code=404,
                detail=f"Layer '{request.layer_id}' not found or not active"
            )

        # Get the GeoJSON data from cache or generate it
        geojson_data, is_cache_hit = await _get_cached_layer_geojson(layer_list, session, redis)

        if not geojson_data:
            raise HTTPException(
                status_code=404,
                detail="No data found for the given layer and filter parameters"
            )

        # Set response headers for JSON
        response_headers = {
            "Content-Type": "application/json",
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "X-Layer-Id": str(layer_list.id),
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type"
        }

        # Return the GeoJSON data as JSON response
        return Response(
            content=json.dumps(geojson_data),
            media_type="application/json",
            headers=response_headers
        )

    except HTTPException:
        # Re-raise HTTP exceptions (they have proper status codes)
        raise
    except ValueError as e:
        logger.error(f"Validation error generating layer GeoJSON: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Invalid parameters for layer GeoJSON: {str(e)}",
            data=None
        )
    except Exception as e:
        # For unexpected errors, log and return StandardResponse
        logger.error(f"Error generating layer GeoJSON: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Error generating layer GeoJSON",
            data=None
        )

##############################################################################
# Main Test Entrypoint
##############################################################################

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Create request objects for testing
    test_request1 = LayerMapRequest(
        layer_id=891
    )

    # Test with disease claims layer
    result1 = test_handler(handler, test_request1, stage='dev')
    print("Disease claims result:", result1)
