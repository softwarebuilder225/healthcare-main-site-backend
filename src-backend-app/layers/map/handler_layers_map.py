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
# Safe Database Field Access - UPDATED for new schema
##############################################################################

def safe_get_display_config(layer_list: LayerList) -> Dict[str, Any]:
    """Safely get display configuration from layer - now returns fallback since config columns removed"""
    try:
        # Since popup_config, legend_config, detail_config, styling_config are removed,
        # return basic fallback structure that will be enhanced later
        return {
            "popup": {},
            "legend": {"type": "categorical", "title": layer_list.name},
            "detail": {},
            "styling": {"fill_color": "#3B82F6", "fill_opacity": 0.6}
        }
    except Exception as e:
        logger.warning(f"Error accessing display config: {e}")
        return {
            "popup": {},
            "legend": {"type": "categorical", "title": layer_list.name},
            "detail": {},
            "styling": {"fill_color": "#3B82F6", "fill_opacity": 0.6}
        }

##############################################################################
# Enhanced Detail Info Extraction - NEW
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
# Enhanced Fallback Configuration with Detail Info - UPDATED
##############################################################################

def generate_enhanced_display_config(layer_list: LayerList, sample_feature: Dict[str, Any], detail_info: Dict[str, Any] = None) -> Dict[str, Any]:
    """Generate enhanced display configuration using sample feature and detail_info"""
    
    # Analyze properties to determine types (excluding unwanted fields)
    property_info = {}
    for key, value in sample_feature.items():
        if key == 'geometry' or key in EXCLUDED_FIELDS:
            continue
            
        prop_type = "text"
        if isinstance(value, (int, float)):
            prop_type = "number"
        elif isinstance(value, str):
            if any(pattern in key.lower() for pattern in ['rate', 'percentage', 'pct']):
                prop_type = "percentage"
            elif any(pattern in key.lower() for pattern in ['cost', 'price', 'amount', 'revenue']):
                prop_type = "currency"
            elif any(pattern in key.lower() for pattern in ['date', 'time', 'year']):
                prop_type = "date"
        
        property_info[key] = {
            'type': prop_type,
            'label': key.replace('_', ' ').replace('-', ' ').title(),
        }

    # Generate popup fields with enhanced labels from detail_info
    popup_fields = []
    title_fields = ['name', 'title', 'county', 'county_name_short', 'ctyname', 'state', 'state_abbr', 'stname']
    
    for i, (key, info) in enumerate(property_info.items()):
        # Check if detail_info has enhanced information for this field
        enhanced_label = info['label']
        enhanced_description = None
        
        if detail_info:
            field_detail = detail_info.get('fields', {}).get(key, {})
            if isinstance(field_detail, dict):
                enhanced_label = field_detail.get('display_name', enhanced_label)
                enhanced_description = field_detail.get('description')
        
        popup_fields.append({
            "key": key,
            "label": enhanced_label,
            "type": info['type'],
            "order": i,
            "show_in_title": key.lower() in title_fields,
            "description": enhanced_description
        })
    
    # Generate detail fields with smart grouping and detail_info enhancement
    detail_fields = []
    for i, (key, info) in enumerate(property_info.items()):
        # Smart grouping
        group = "general"
        if any(term in key.lower() for term in ['pop', 'age', 'male', 'female', 'demographic']):
            group = "demographics"
        elif any(term in key.lower() for term in ['claim', 'patient', 'icd', 'disease', 'medical', 'cancer']):
            group = "medical"
        elif any(term in key.lower() for term in ['county', 'state', 'city', 'location', 'fips']):
            group = "location"
        
        # Enhanced field info from detail_info
        enhanced_label = info['label']
        enhanced_description = None
        
        if detail_info:
            field_detail = detail_info.get('fields', {}).get(key, {})
            if isinstance(field_detail, dict):
                enhanced_label = field_detail.get('display_name', enhanced_label)
                enhanced_description = field_detail.get('description')
        
        detail_fields.append({
            "key": key,
            "label": enhanced_label,
            "type": info['type'],
            "group": group,
            "order": i,
            "show_chart": info['type'] == "number",
            "description": enhanced_description
        })

    # Enhanced legend with detail_info
    legend_config = {
        "type": "categorical",
        "title": layer_list.name,
        "items": [{"color": "#3B82F6", "label": layer_list.name}],
        "position": "bottom-right",
        "show_null_values": True
    }
    
    # Check if detail_info has choropleth configuration
    if detail_info and 'choropleth' in detail_info:
        choropleth_info = detail_info['choropleth']
        if isinstance(choropleth_info, dict):
            legend_config.update({
                "type": "choropleth",
                "field": choropleth_info.get('field'),
                "color_scheme": choropleth_info.get('color_scheme', 'Blues'),
                "breaks": choropleth_info.get('breaks', [])
            })

    # Enhanced styling with detail_info
    styling_config = {
        "fill_color": "#3B82F6",
        "fill_opacity": 0.6,
        "stroke_color": "#FFFFFF",
        "stroke_width": 1.5,
        "stroke_opacity": 0.9
    }
    
    if detail_info and 'styling' in detail_info:
        styling_info = detail_info['styling']
        if isinstance(styling_info, dict):
            styling_config.update(styling_info)

    return {
        "popup": {
            "title_fields": title_fields,
            "fields": popup_fields,
            "max_width": 300,
            "show_coordinates": False
        },
        "legend": legend_config,
        "detail": {
            "fields": detail_fields,
            "groups": {
                "general": "General Information",
                "location": "Location Information", 
                "demographics": "Demographics",
                "medical": "Medical Information"
            },
            "show_raw_data": True,
            "external_links": detail_info.get('external_links', []) if detail_info else []
        },
        "styling": styling_config
    }

##############################################################################
# GeoJSON Creation Utility - UPDATED to exclude specified fields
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
            
            # Filter out None values and excluded fields from properties
            filtered_properties = {
                k: v for k, v in properties.items() 
                if v is not None and k not in EXCLUDED_FIELDS
            }
            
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
    # Use enhanced prefix for the new response format
    key_data = f"enhanced_layer_geojson_v2:{layer_identifier}:{filters_str}"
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
# Dynamic Layer Data Fetcher with Detail Info - UPDATED to exclude specified fields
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
                # Removed 'fips_id' and 'id' from this list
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
# Main Enhanced Cache Handler - UPDATED
##############################################################################

async def _get_cached_enhanced_layer_geojson(layer_list: LayerList, db: DBSession, redis: RedisSession) -> Tuple[dict, bool]:
    """Get enhanced layer GeoJSON from Redis cache or generate it if not cached"""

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

    logger.info(f"Getting enhanced layer GeoJSON for {layer_list.id}")
    
    # Generate cache key using layer_id
    cache_key = _generate_cache_key(str(layer_list.id), filters)
    
    # Check if the enhanced data is in Redis cache
    is_cache_hit = False
    enhanced_geojson_data = None

    # Try to get from cache first
    try:
        cached_data = await asyncio.wait_for(redis.get(cache_key), timeout=CACHE_TIMEOUT)
        if cached_data:
            try:
                # Check if data is compressed (gzip magic number: 0x1f, 0x8b)
                if isinstance(cached_data, bytes) and len(cached_data) >= 2 and cached_data[:2] == b'\x1f\x8b':
                    enhanced_geojson_data = decompress_json_data(cached_data)
                elif isinstance(cached_data, bytes):
                    enhanced_geojson_data = json.loads(cached_data.decode('utf-8'))
                else:
                    enhanced_geojson_data = json.loads(cached_data)
                
                logger.info(f"Enhanced cache hit for layer {layer_list.id}")
                is_cache_hit = True
            except Exception as e:
                logger.warning(f"Failed to parse cached data for layer {layer_list.id}: {e}")
        else:
            logger.info(f"Enhanced cache miss for layer {layer_list.id}")
    except asyncio.TimeoutError:
        logger.warning(f"Redis cache read timeout for layer {layer_list.id}")
    except Exception as e:
        logger.warning(f"Redis cache error: {str(e)}")
    
    # If not in cache, generate the enhanced data
    if not is_cache_hit:
        try:
            # Fetch the layer data (now includes detail_info if available)
            records = await fetch_layer_data(db, layer_list)
            
            if not records:
                logger.warning(f"No data found for layer {layer_list.id}")
                return None, False

            # Extract and merge detail_info from records
            merged_detail_info = extract_detail_info_from_records(records)

            # Generate the GeoJSON (removing detail_info from individual features to avoid duplication)
            cleaned_records = []
            for record in records:
                cleaned_record = {k: v for k, v in record.items() if k != 'detail_info'}
                cleaned_records.append(cleaned_record)
            
            geojson_data = await _generate_layer_geojson(layer_list.id, cleaned_records)

            # Generate enhanced display configuration using merged detail_info
            if geojson_data['features']:
                sample_feature = geojson_data['features'][0].get('properties', {})
                display_config = generate_enhanced_display_config(layer_list, sample_feature, merged_detail_info)
                logger.info(f"Generated enhanced display config for layer {layer_list.id} with detail_info")
            else:
                display_config = safe_get_display_config(layer_list)
                logger.info(f"Using basic display config for layer {layer_list.id}")

            # Create enhanced response structure
            enhanced_geojson_data = {
                "type": geojson_data["type"],
                "features": geojson_data["features"],
                "metadata": {
                    "layer_id": layer_list.id,
                    "layer_name": layer_list.name,
                    "table_name": layer_list.layer_table_name,
                    "cache_hit": is_cache_hit,
                    "properties": [prop for prop in layer_list.map_properties if prop not in EXCLUDED_FIELDS],
                    "filters": {
                        k: v for k, v in {
                            "l1": f"{layer_list.l1_name}: {layer_list.l1_v_label}" if layer_list.l1_v_value else None,
                            "l2": f"{layer_list.l2_name}: {layer_list.l2_v_label}" if layer_list.l2_v_value else None,
                            "l3": f"{layer_list.l3_name}: {layer_list.l3_v_label}" if layer_list.l3_v_value else None,
                        }.items() if v
                    }
                },
                "display": display_config,
            }

            # Store in Redis cache with compression
            try:
                compressed_data = compress_json_data(enhanced_geojson_data)
                await asyncio.wait_for(
                    redis.setex(cache_key, CACHE_TTL, compressed_data),
                    timeout=CACHE_TIMEOUT
                )
                logger.info(f"Cached enhanced layer data for {layer_list.id}")
            except Exception as e:
                logger.warning(f"Could not cache enhanced layer data: {str(e)}")

        except Exception as e:
            logger.error(f"Error generating enhanced layer GeoJSON: {str(e)}", exc_info=True)
            raise

    return enhanced_geojson_data, is_cache_hit

##############################################################################
# Enhanced Main Handler - ROBUST ERROR HANDLING
##############################################################################

async def handler(request: LayerMapRequest, session: DBSession, redis: RedisSession):
    """
    Enhanced handler for layer map data - returns GeoJSON with display configuration
    REPLACES your existing handler function with robust error handling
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

        # Get the enhanced GeoJSON data from cache or generate it
        enhanced_geojson_data, is_cache_hit = await _get_cached_enhanced_layer_geojson(layer_list, session, redis)

        if not enhanced_geojson_data:
            logger.error(f"No data generated for layer {request.layer_id}")
            raise HTTPException(
                status_code=404,
                detail="No data found for the given layer and filter parameters"
            )

        # Update cache hit status in metadata
        enhanced_geojson_data["metadata"]["cache_hit"] = is_cache_hit

        # Set response headers for JSON
        response_headers = {
            "Content-Type": "application/json",
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS",
            "X-Layer-Id": str(layer_list.id),
            "X-Enhanced": "true",  # Indicate this is enhanced response
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type"
        }

        # Return the enhanced GeoJSON data as JSON response
        logger.info(f"Successfully returning enhanced data for layer {request.layer_id}")
        return Response(
            content=json.dumps(enhanced_geojson_data, default=str),  # default=str handles datetime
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

    # Test enhanced functionality
    test_request = LayerMapRequest(layer_id=889)
    result = test_handler(handler, test_request, stage='dev')
    print("Enhanced result:", result)