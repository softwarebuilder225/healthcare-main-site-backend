import logging
import json
import os
import base64
import gzip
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

# Create a single shared thread pool at module level (same as map_site_list)
MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)  # Optimal for I/O bound tasks
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)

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
            # Convert via float first to handle "2024.0"
            return int(float(str(value)))
        except (ValueError, TypeError):
            logger.warning(
                f"Could not convert {value} to integer for column {column_name}")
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
            logger.warning(
                f"Could not convert {value} to float for column {column_name}")
            return str(value)

    # Default to string for text columns (like icd10_code, names, etc.)
    else:
        return str(value)

##############################################################################
# Cache Compression Utilities
##############################################################################


def compress_geojson_for_cache(geojson_data: dict) -> str:
    """Compress GeoJSON data for Redis cache storage"""
    try:
        # Create compact JSON (no whitespace)
        json_str = json.dumps(geojson_data, separators=(',', ':'))

        # Compress with gzip
        json_bytes = json_str.encode('utf-8')
        compressed_data = gzip.compress(json_bytes)

        # Encode to base64 for Redis storage
        encoded_data = base64.b64encode(compressed_data).decode('utf-8')

        # Log compression stats
        original_size = len(json_bytes)
        compressed_size = len(compressed_data)
        compression_ratio = compressed_size / original_size

        logger.info(f"Cache compression: {original_size:,} -> {compressed_size:,} bytes "
                    f"({compression_ratio:.1%} of original, {len(encoded_data):,} chars encoded)")

        return encoded_data

    except Exception as e:
        logger.error(f"Error compressing GeoJSON for cache: {str(e)}")
        raise


def decompress_geojson_from_cache(encoded_data: str) -> dict:
    """Decompress GeoJSON data from Redis cache"""
    try:
        # Decode from base64
        compressed_data = base64.b64decode(encoded_data)

        # Decompress with gzip
        decompressed_data = gzip.decompress(compressed_data)

        # Parse JSON
        geojson_data = json.loads(decompressed_data.decode('utf-8'))

        logger.info(f"Cache decompression: {len(encoded_data):,} chars -> "
                    f"{len(decompressed_data):,} bytes -> "
                    f"{len(geojson_data.get('features', []))} features")

        return geojson_data

    except Exception as e:
        logger.error(f"Error decompressing GeoJSON from cache: {str(e)}")
        raise

##############################################################################
# GeoJSON Creation Utility (Replaces MVT creation)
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

            # Debug: Log coordinate info for first few features
            if len(records) <= 5:  # Only log for small datasets to avoid spam
                if shapely_geom.geom_type == 'Point':
                    logger.info(
                        f"BACKEND GeoJSON - Point: {shapely_geom.x}, {shapely_geom.y}")
                elif shapely_geom.geom_type == 'Polygon':
                    centroid = shapely_geom.centroid
                    logger.info(
                        f"BACKEND GeoJSON - Polygon centroid: {centroid.x}, {centroid.y}")

            # Filter out None values from properties
            filtered_properties = {k: v for k,
                                   v in properties.items() if v is not None}

            return {
                "type": "Feature",
                "geometry": mapping(shapely_geom),
                "properties": filtered_properties,
            }
        except Exception as e:
            logger.warning(f"Geometry mapping failed: {e}")
            return None

    # Use the shared thread pool (same pattern as map_site_list)
    features_or_none = list(THREAD_POOL.map(process_record, records))

    # Filter out None values
    features = [f for f in features_or_none if f is not None]

    # Create GeoJSON FeatureCollection
    geojson = {
        "type": "FeatureCollection",
        "features": features
    }

    logger.info(
        f"Generated GeoJSON with {len(features)} features for layer {layer_id}")

    return geojson

##############################################################################
# Cache Key Generation (Same pattern as map_site_list)
##############################################################################


def _generate_cache_key(layer_identifier: str, filters: Optional[Dict[str, Any]]) -> str:
    """Generate a unique cache key based on layer identifier and filters (same pattern as map_site_list)"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Use different prefix for GeoJSON cache
    key_data = f"layer_geojson_compressed:{layer_identifier}:{filters_str}"
    return key_data

##############################################################################
# Layer Validation - Modified to return LayerList object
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
# Dynamic Layer Data Fetcher - Same as before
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
            raise HTTPException(
                status_code=500, detail=f"No map_properties configured for layer {layer_list.id}")

        # Always include geometry column along with map_properties
        columns_list = list(map_properties)
        if 'geometry' not in [col.lower() for col in columns_list]:
            columns_list.append('geometry')  # Add geometry column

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
            # Convert to appropriate type based on column name
            params['l1_value'] = convert_value_to_appropriate_type(
                layer_list.l1_v_value, layer_list.l1_id)

        # Add L2 filter if provided
        if layer_list.l2_id and layer_list.l2_v_value is not None:
            where_conditions.append(f"{layer_list.l2_id} = :l2_value")
            # Convert to appropriate type based on column name
            params['l2_value'] = convert_value_to_appropriate_type(
                layer_list.l2_v_value, layer_list.l2_id)

        # Add L3 filter if provided
        if layer_list.l3_id and layer_list.l3_v_value is not None:
            where_conditions.append(f"{layer_list.l3_id} = :l3_value")
            # Convert to appropriate type based on column name
            params['l3_value'] = convert_value_to_appropriate_type(
                layer_list.l3_v_value, layer_list.l3_id)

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

        logger.info(
            f"Fetched {len(rows)} records for layer {table_name} in {time.time() - start_time:.2f} seconds")

        return [dict(row) for row in rows]

    except Exception as e:
        logger.error(f"Error fetching layer data: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Error fetching layer data: {str(e)}")

##############################################################################
# Main Cache Handler - Updated with Compression
##############################################################################


async def _get_cached_layer_geojson(layer_list: LayerList, db: DBSession, redis: RedisSession) -> Tuple[dict, bool]:
    """Get layer GeoJSON from Redis cache or generate it if not cached - WITH COMPRESSION"""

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

    logger.info(
        f"Getting layer GeoJSON for {layer_list.id} with filters={filters}")

    # Generate cache key using layer_id (which is unique, unlike layer_table_name)
    cache_key = _generate_cache_key(str(layer_list.id), filters)

    # Check if the data is in Redis cache
    is_cache_hit = False
    geojson_data = None

    # Try to get from cache first - WITH DECOMPRESSION
    try:
        cached_compressed_data = await redis.get(cache_key)
        if cached_compressed_data:
            try:
                # Decompress the cached data
                geojson_data = decompress_geojson_from_cache(
                    cached_compressed_data)
                logger.info(
                    f"Cache HIT for layer {layer_list.id} - decompressed successfully")
                is_cache_hit = True

            except Exception as decomp_error:
                logger.warning(
                    f"Failed to decompress cached data for layer {layer_list.id}: {decomp_error}")
                # Continue to regenerate data if decompression fails
                is_cache_hit = False
        else:
            logger.info(
                f"Cache MISS for layer {layer_list.id} - no cached data found")
    except Exception as e:
        logger.warning(
            f"Redis cache access error for layer {layer_list.id}: {str(e)}")

    # If not in cache or decompression failed, generate the data
    if not is_cache_hit:
        try:
            # Fetch the layer data using the already-fetched LayerList object
            records = await fetch_layer_data(db, layer_list)

            if not records:
                logger.warning(
                    f"No data found for layer {layer_list.id} with given filters")
                return None, False

            # Generate the GeoJSON
            geojson_data = await _generate_layer_geojson(layer_list.id, records)

            # Store compressed data in Redis cache - WITH COMPRESSION
            try:
                compressed_data = compress_geojson_for_cache(geojson_data)

                await redis.setex(cache_key, CACHE_TTL, compressed_data)
                logger.info(
                    f"Stored COMPRESSED layer GeoJSON in cache: {cache_key}")

            except Exception as cache_error:
                logger.warning(
                    f"Could not store compressed layer GeoJSON in Redis cache: {str(cache_error)}")
                # Continue without caching - the data is still valid

        except Exception as e:
            logger.error(
                f"Error generating layer GeoJSON: {str(e)}", exc_info=True)
            raise

    return geojson_data, is_cache_hit

##############################################################################
# Main Handler - Updated for GeoJSON Response
##############################################################################


async def handler(request: LayerMapRequest, session: DBSession, redis: RedisSession):
    """
    Generic handler for any layer map data - returns GeoJSON with compressed caching.
    Uses compression to store large GeoJSON datasets efficiently in Redis.
    """
    try:
        # Validate layer access and get the LayerList object
        layer_list = await validate_layer_access(request, session)
        if not layer_list:
            raise HTTPException(
                status_code=404,
                detail=f"Layer '{request.layer_id}' not found or not active"
            )

        # Get the GeoJSON data from cache (compressed) or generate it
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
            "X-Features": str(len(geojson_data.get('features', []))),
            "X-Compression": "gzip" if is_cache_hit else "none",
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
        layer_id=890
    )

    # Test with disease claims layer
    result1 = test_handler(handler, test_request1, stage='dev')
    print("Disease claims result:", result1)
