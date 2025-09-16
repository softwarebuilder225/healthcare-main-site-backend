import logging
import json
import os
import base64
import gzip
import asyncio
import numpy as np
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

# Fields to exclude from response data
EXCLUDED_FIELDS = {'fips_id', 'id', 'icd_claim_category'}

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
# Choropleth Generation
##############################################################################

def generate_choropleth_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Generate choropleth metadata from the records data - using raw values"""
    
    # Default choropleth metadata for when no suitable property is found
    default_metadata = {
        "enabled": False,
        "property_name": None,
        "colors": [],
        "breaks": [],
        "message": "No suitable numeric property found for choropleth mapping"
    }
    
    if not records:
        return default_metadata
    
    # Define numeric properties to consider for choropleth (in order of preference)
    choropleth_candidates = [
        'claims', 'patients', 'count', 'total', 'rate', 'percentage', 'pct',
        'value', 'amount', 'score', 'tot_pop', 'tot_male', 'tot_female',
        'population', 'cases', 'incidents', 'occurrences'
    ]
    
    # Find the best numeric property for choropleth
    best_property = None
    property_values = []
    
    for candidate in choropleth_candidates:
        # Check if this property exists and has numeric values
        values = []
        for record in records:
            if candidate in record and record[candidate] is not None:
                try:
                    val = float(record[candidate])
                    if not np.isnan(val) and not np.isinf(val):
                        values.append(val)
                except (ValueError, TypeError):
                    continue
        
        # Need at least 3 unique values for meaningful choropleth
        if len(values) >= 3 and len(set(values)) >= 3:
            best_property = candidate
            property_values = values
            break
    
    if not best_property or not property_values:
        return default_metadata
    
    # Calculate statistics
    property_values = np.array(property_values)
    min_val = np.min(property_values)
    max_val = np.max(property_values)
    
    # Create 5 breaks using quantiles for better distribution
    # These breaks will be used directly with raw values
    try:
        breaks = np.percentile(property_values, [20, 35, 50, 65, 80]).tolist()
        # Ensure breaks are unique and properly ordered
        breaks = sorted(list(set(breaks)))
        
        # If we don't have enough unique breaks, use linear spacing
        if len(breaks) < 4:
            breaks = np.linspace(min_val, max_val, 6)[1:-1].tolist()
        
        # Ensure we have exactly 5 breaks
        while len(breaks) < 5:
            # Add intermediate values if needed
            if len(breaks) == 4:
                # Add one more break
                mid_point = (max_val + breaks[-1]) / 2
                breaks.append(mid_point)
            elif len(breaks) < 4:
                # Use linear spacing as fallback
                breaks = np.linspace(min_val, max_val, 6)[1:-1].tolist()
                break
        
        # Take only first 5 breaks and round them
        breaks = [round(b, 2) for b in sorted(breaks)[:5]]
            
    except Exception as e:
        logger.warning(f"Error calculating breaks: {e}")
        # Fallback to linear spacing
        breaks = np.linspace(min_val, max_val, 6)[1:-1].tolist()
        breaks = [round(b, 2) for b in breaks]
    
    # Define a color scheme (6 colors for 5 breaks)
    colors = [
        "#7289dc",  # Light blue
        "#48e9ed",  # Cyan
        "#3ef436",  # Green
        "#e1e931",  # Yellow
        "#fd8015",  # Orange
        "#ff0300"   # Red
    ]
    
    logger.info(f"Generated choropleth for {best_property}: breaks={breaks}, min={min_val}, max={max_val}")
    
    return {
        "enabled": True,
        "property_name": best_property,
        "colors": colors,
        "breaks": breaks,
        "min_value": float(min_val),
        "max_value": float(max_val),
        "message": f"Choropleth mapping enabled for {best_property}"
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
# Feature Enhancement
##############################################################################

def create_popup_info(properties: Dict[str, Any]) -> Dict[str, Any]:
    """Create popup info with key-value pairs"""
    popup_info = {}
    
    # Define title fields in order of preference
    title_fields = ['name', 'county_name_short', 'ctyname', 'state_abbr', 'stname']
    
    # Find the best title
    title = None
    for field in title_fields:
        if field in properties and properties[field]:
            title = str(properties[field])
            break
    
    if not title:
        title = "Feature"
    
    popup_info['title'] = title
    
    # Add key properties for popup display
    display_fields = {}
    
    # Fields to exclude from popup (in addition to EXCLUDED_FIELDS)
    popup_excluded_fields = {
        'claim_year', 'county_name_short', 'patients', 'icd10_code'
    }
    
    for key, value in properties.items():
        if key == 'geometry' or key in EXCLUDED_FIELDS or key in popup_excluded_fields or value is None:
            continue
            
        # Create display label
        display_key = key.replace('_', ' ').replace('-', ' ').title()
        
        # Format value
        if isinstance(value, (int, float)):
            if key.lower() in ['claims', 'tot_pop', 'tot_male', 'tot_female']:
                display_value = f"{value:,}"  # Add commas for large numbers
            else:
                display_value = str(value)
        else:
            display_value = str(value)
        
        display_fields[display_key] = display_value
    
    popup_info['fields'] = display_fields
    
    return popup_info

def create_detail_info(properties: Dict[str, Any], detail_info: Dict[str, Any] = None) -> Dict[str, Any]:
    """Create detail info with enhanced descriptions"""
    detail = {}
    
    for key, value in properties.items():
        if key == 'geometry' or key in EXCLUDED_FIELDS or value is None:
            continue
        
        # Default display information
        display_key = key.replace('_', ' ').replace('-', ' ').title()
        description = None
        
        # Try to get enhanced info from detail_info
        if detail_info and 'fields' in detail_info:
            field_detail = detail_info['fields'].get(key, {})
            if isinstance(field_detail, dict):
                display_key = field_detail.get('display_name', display_key)
                description = field_detail.get('description')
        
        detail[key] = {
            'label': display_key,
            'value': value,
            'description': description
        }
    
    return detail

##############################################################################
# GeoJSON Creation
##############################################################################

async def _generate_layer_geojson(layer_id: int, records: List[dict], merged_detail_info: Dict[str, Any] = None) -> dict:
    """Generate GeoJSON with popup and detail info in each feature"""

    def process_record(record):
        properties = record.copy()
        geometry = properties.pop('geometry', None)
        
        # Remove detail_info from properties to avoid duplication
        properties.pop('detail_info', None)
        
        if not geometry:
            return None
        try:
            if hasattr(geometry, 'data'):
                # Extract the raw WKB data
                wkb_data = geometry.data
            else:
                wkb_data = geometry
                
            shapely_geom = wkb.loads(wkb_data)

            # Filter out None values and excluded fields from properties
            filtered_properties = {
                k: v for k, v in properties.items() 
                if v is not None and k not in EXCLUDED_FIELDS
            }
            
            # Add popup and detail info to properties
            filtered_properties['popup'] = create_popup_info(filtered_properties)
            filtered_properties['detail'] = create_detail_info(filtered_properties, merged_detail_info)
            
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
# Extract Detail Info from Records
##############################################################################

def extract_detail_info_from_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract and merge detail_info from records if available"""
    detail_info_merged = {}
    
    for record in records:
        detail_info = record.get('detail_info')
        if detail_info and isinstance(detail_info, dict):
            # Merge detail_info, preserving existing structure
            for key, value in detail_info.items():
                if key not in detail_info_merged:
                    detail_info_merged[key] = value
                elif isinstance(value, dict) and isinstance(detail_info_merged[key], dict):
                    detail_info_merged[key].update(value)
    
    return detail_info_merged

##############################################################################
# Cache Key Generation
##############################################################################

def _generate_cache_key(layer_identifier: str, filters: Optional[Dict[str, Any]]) -> str:
    """Generate a unique cache key based on layer identifier and filters"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Use prefix for the new response format
    key_data = f"_layer_geojson_v1:{layer_identifier}:{filters_str}"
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
    Now includes detail_info field when available and excludes specified fields.
    """
    try:
        # Get map_properties from the already-fetched LayerList object
        map_properties = layer_list.map_properties
        
        if not map_properties:
            logger.error(f"No map_properties found for layer {layer_list.id}")
            raise HTTPException(status_code=500, detail=f"No map_properties configured for layer {layer_list.id}")

        # Start with core columns, excluding unwanted fields
        columns_list = [col for col in map_properties if col not in EXCLUDED_FIELDS]
        if 'geometry' not in [col.lower() for col in columns_list]:
            columns_list.append('geometry')

        # Build the base query first to test what columns exist
        schema = 'map_layers'
        table_name = layer_list.layer_table_name
        
        # Test query to see what columns are available
        try:
            test_query = f"SELECT * FROM {schema}.{table_name} LIMIT 1"
            test_result = await session.execute(text(test_query))
            available_columns = list(test_result.keys()) if test_result.keys() else []
            
            # Add detail_info if it exists in the table
            if 'detail_info' in available_columns and 'detail_info' not in columns_list:
                columns_list.append('detail_info')
            
            # Add additional fields only if they exist and are not excluded
            additional_fields = [
                'county_name_short', 'state_abbr', 'ctyname', 'stname', 'claim_year', 'year',
                'icd10_code', 'icd10_description', 'cancer_type', 'claims', 'patients',
                'tot_pop', 'tot_male', 'tot_female', 'name'
            ]
            
            for field in additional_fields:
                if field in available_columns and field not in columns_list and field not in EXCLUDED_FIELDS:
                    columns_list.append(field)
                    
        except Exception as e:
            logger.warning(f"Could not get available columns for {table_name}: {e}")
            # Continue with just the basic columns
            pass
            
        columns = ",".join(set(columns_list))  # Remove duplicates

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
# Cache Handler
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
    
    # Generate cache key using layer_id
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
                    geojson_data = decompress_json_data(cached_data)
                elif isinstance(cached_data, bytes):
                    geojson_data = json.loads(cached_data.decode('utf-8'))
                else:
                    geojson_data = json.loads(cached_data)
                
                logger.info(f"Cache hit for layer {layer_list.id}")
                is_cache_hit = True
            except Exception as e:
                logger.warning(f"Failed to parse cached data for layer {layer_list.id}: {e}")
        else:
            logger.info(f"Cache miss for layer {layer_list.id}")
    except asyncio.TimeoutError:
        logger.warning(f"Redis cache read timeout for layer {layer_list.id}")
    except Exception as e:
        logger.warning(f"Redis cache error: {str(e)}")
    
    # If not in cache, generate the data
    if not is_cache_hit:
        try:
            # Fetch the layer data (includes detail_info if available)
            records = await fetch_layer_data(db, layer_list)
            
            if not records:
                logger.warning(f"No data found for layer {layer_list.id}")
                return None, False

            # Generate choropleth metadata using raw values
            choropleth_metadata = generate_choropleth_metadata(records)

            # Extract and merge detail_info from records
            merged_detail_info = extract_detail_info_from_records(records)

            # Generate the GeoJSON with popup/detail in each feature
            geojson_result = await _generate_layer_geojson(layer_list.id, records, merged_detail_info)

            # Create response structure with choropleth metadata
            geojson_data = {
                "type": geojson_result["type"],
                "features": geojson_result["features"],
                "metadata": {
                    "layer_id": layer_list.id,
                    "layer_name": layer_list.name,
                    "feature_count": len(geojson_result["features"]),
                    "cache_hit": is_cache_hit,
                    "choropleth": choropleth_metadata
                }
            }

            # Store in Redis cache with compression
            try:
                compressed_data = compress_json_data(geojson_data)
                await asyncio.wait_for(
                    redis.setex(cache_key, CACHE_TTL, compressed_data),
                    timeout=CACHE_TIMEOUT
                )
                logger.info(f"Cached layer data for {layer_list.id}")
            except Exception as e:
                logger.warning(f"Could not cache layer data: {str(e)}")

        except Exception as e:
            logger.error(f"Error generating layer GeoJSON: {str(e)}", exc_info=True)
            raise

    return geojson_data, is_cache_hit

##############################################################################
# Main Handler
##############################################################################

async def handler(request: LayerMapRequest, session: DBSession, redis: RedisSession):
    """
    handler for layer map data - returns GeoJSON with popup/detail in features
    """
    try:
        # Validate layer access and get the LayerList object
        layer_list = await validate_layer_access(request, session)
        if not layer_list:
            logger.error(f"Layer {request.layer_id} not found or not active")
            raise HTTPException(
                status_code=404,
                detail=f"Layer '{request.layer_id}' not found or not active"
            )

        # Get the GeoJSON data from cache or generate it
        geojson_data, is_cache_hit = await _get_cached_layer_geojson(layer_list, session, redis)

        if not geojson_data:
            logger.error(f"No data generated for layer {request.layer_id}")
            raise HTTPException(
                status_code=404,
                detail="No data found for the given layer and filter parameters"
            )

        # Update cache hit status in metadata
        geojson_data["metadata"]["cache_hit"] = is_cache_hit

        # Set response headers for JSON
        response_headers = {
            "Content-Type": "application/json",
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type"
        }

        # Return the GeoJSON data as JSON response
        logger.info(f"Successfully returning data for layer {request.layer_id}")
        return Response(
            content=json.dumps(geojson_data, default=str),
            media_type="application/json",
            headers=response_headers
        )

    except HTTPException as http_exc:
        # Re-raise HTTP exceptions (they have proper status codes)
        logger.error(f"HTTPException for layer {request.layer_id}: {http_exc.detail}")
        raise http_exc
    except ValueError as ve:
        logger.error(f"Validation error for layer {request.layer_id}: {str(ve)}")
        return Response(
            content=json.dumps({
                "error": f"Invalid parameters: {str(ve)}",
                "layer_id": request.layer_id
            }),
            status_code=400,
            media_type="application/json"
        )
    except Exception as e:
        # For unexpected errors, log and return proper error response
        logger.error(f"Unexpected error for layer {request.layer_id}: {str(e)}", exc_info=True)
        return Response(
            content=json.dumps({
                "error": "Error generating layer data",
                "layer_id": request.layer_id,
                "message": str(e)
            }),
            status_code=500,
            media_type="application/json"
        )

##############################################################################
# Test Entry Point
##############################################################################

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test functionality
    test_request = LayerMapRequest(layer_id=891)
    result = test_handler(handler, test_request, stage='dev')
    print("result:", result)