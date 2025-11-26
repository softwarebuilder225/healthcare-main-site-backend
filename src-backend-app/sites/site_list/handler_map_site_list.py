import logging
import mercantile
import mapbox_vector_tile
import math
import hashlib
import json
import os
from functools import lru_cache


import asyncio
from datetime import datetime, timedelta
from sqlalchemy import select, func, or_

from fastapi import Depends, Path, HTTPException, Query, Response
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field
from shapely.geometry import Point

from common.db.dependencies import DBSession
from common.cache.redis_config import get_redis_client
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteNameLocation
from common.sqlalchemy_models.sites.metrics import SiteStatistics
from common.sqlalchemy_models.user.saved_sites import UserSavedSite
from common.utils.site_filter_processor import SiteFilterProcessor

import concurrent.futures

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Cache TTL in seconds (7 days)
CACHE_TTL = 604800  # 7 days

# Create a single shared thread pool at module level
MAX_WORKERS = min(32, os.cpu_count() * 2 + 1)  # Optimal for I/O bound tasks
THREAD_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS)


# Pydantic model for Map Site List requests
class MapSiteListForm(BaseModel):
    z: int = Field(..., ge=0, le=22, description="Zoom level for the map tile")
    x: int = Field(..., ge=0, description="X coordinate of the map tile")
    y: int = Field(..., ge=0, description="Y coordinate of the map tile")
    user_id: Optional[int] = Field(default=None, description="User ID for personalized results")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="Filters to apply to the site list")
    format: str = Field(default="geojson", description="Output format: 'mvt' for vector tiles or 'geojson' for GeoJSON")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "z": 10,
                "x": 512,
                "y": 512,
                "format": "geojson",
                "filters": {
                    "nlq": "find sites recruiting for breast cancer", 
                    "conditions": ["breast cancer"],
                    "sponsors": ["Pfizer"],
                    "recruit_status": "RECRUITING",
                    "state": "CA",
                    "city": "San Francisco",
                    "facility_name": "Mayo Clinic",
                    "nct_id": "NCT04567890",
                    "site_tags": ["teaching_hospital", "level_1_trauma"],
                    "org_id": 123
                }
            }
        }
    }

async def _generate_tile(z: int, x: int, y: int, sites):
    """Generate vector tiles from site data using shared thread pool for CPU-bound processing"""
    
    def process_site(site):
        if site.latitude is None or site.longitude is None:
            return None
            
        # Create properties efficiently
        properties = {}
        if site.id:
            properties["i"] = site.id
        if site.profile_id:
            properties["p"] = site.profile_id
        if site.name:
            properties["n"] = site.name
        if getattr(site, 'city', None):
            properties["c"] = site.city
        if getattr(site, 'state', None):
            properties["s"] = site.state
        if getattr(site, 'zip', None):
            properties["z"] = site.zip
        if getattr(site, 'primary_photo_url', None):
            properties["m"] = site.primary_photo_url
        
        # Add stats compactly
        stats = [
            getattr(site, 'recruiting_trials_count', 0) or 0,
            getattr(site, 'unique_sponsors_count', 0) or 0,
            getattr(site, 'unique_conditions_count', 0) or 0,
            getattr(site, 'total_trials_count', 0) or 0
        ]
        
        if any(stats):
            properties["x"] = f"{stats[0]},{stats[1]},{stats[2]},{stats[3]}"
        
        return {
            "geometry": {
                "type": "Point",
                "coordinates": [float(site.longitude), float(site.latitude)]
            },
            "properties": properties
        }
    
    # Use the shared thread pool
    features_or_none = list(THREAD_POOL.map(process_site, sites))
    
    # Filter out None values
    features = [f for f in features_or_none if f is not None]
    
    # Create the tile - UPDATE: Use the new signature with default_options
    tile_data = mapbox_vector_tile.encode(
        {
            "name": "sites",
            "features": features
        },
        default_options={
            "quantize_bounds": mercantile.bounds(x, y, z),
            "extents": 4096
        }
    )
    
    return tile_data

async def _generate_geojson(z: int, x: int, y: int, sites):
    """Generate GeoJSON from site data using the same property names as MVT"""
    
    def process_site(site):
        if site.latitude is None or site.longitude is None:
            return None
            
        # Create properties with SAME names as MVT for consistency
        properties = {}
        if site.id:
            properties["i"] = site.id
        if site.profile_id:
            properties["p"] = site.profile_id
        if site.name:
            properties["n"] = site.name
        if getattr(site, 'city', None):
            properties["c"] = site.city
        if getattr(site, 'state', None):
            properties["s"] = site.state
        if getattr(site, 'zip', None):
            properties["z"] = site.zip
        if getattr(site, 'primary_photo_url', None):
            properties["m"] = site.primary_photo_url
        
        # Add stats compactly (same as MVT)
        stats = [
            getattr(site, 'recruiting_trials_count', 0) or 0,
            getattr(site, 'unique_sponsors_count', 0) or 0,
            getattr(site, 'unique_conditions_count', 0) or 0,
            getattr(site, 'total_trials_count', 0) or 0
        ]
        
        if any(stats):
            properties["x"] = f"{stats[0]},{stats[1]},{stats[2]},{stats[3]}"
        
        return {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [float(site.longitude), float(site.latitude)]
            },
            "properties": properties
        }
    
    # Use the shared thread pool
    features_or_none = list(THREAD_POOL.map(process_site, sites))
    
    # Filter out None values
    features = [f for f in features_or_none if f is not None]
    
    # Create GeoJSON FeatureCollection
    geojson = {
        "type": "FeatureCollection",
        "features": features
    }
    
    return json.dumps(geojson)

def _generate_cache_key(z: int, x: int, y: int, filters: Optional[Dict[str, Any]], format: str = "geojson") -> str:
    """Generate a unique cache key based on tile coordinates, filters, and format"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Include format in cache key
    key_data = f"tile:{format}:{z}:{x}:{y}:{filters_str}"
    return key_data

# Modified _get_user_saved_sites_in_bounds function using PostGIS functions
async def _get_user_saved_sites_in_bounds(db: DBSession, user_id: int, bounds: Tuple[float, float, float, float]) -> set:
    """Get all site IDs saved by this user within the specified bounds using spatial index"""
    if not user_id:
        return set()
    
    min_lon, min_lat, max_lon, max_lat = bounds
    
    try:
        # Create a bounding box for the query using PostGIS functions with explicit ST_Contains
        bbox_query = (
            select(UserSavedSite.site_id)
            .distinct()
            .join(
                KitsaSiteNameLocation,
                UserSavedSite.site_id == KitsaSiteNameLocation.site_id
            )
            .where(
                UserSavedSite.user_id == user_id,
                # Use ST_Contains explicitly instead of .contains() Python method
                func.ST_Contains(
                    func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
                    func.ST_SetSRID(
                        func.ST_MakePoint(
                            KitsaSiteNameLocation.longitude, 
                            KitsaSiteNameLocation.latitude
                        ), 
                        4326
                    )
                )
            )
        )
        
        result = await db.execute(bbox_query)
        return {row[0] for row in result.all()}
    except Exception as e:
        logger.error(f"Error fetching saved sites: {str(e)}", exc_info=True)
        return set()

async def _apply_saved_status_to_tile(tile_data: bytes, saved_sites: set) -> bytes:
    """Apply saved site status to a tile using external saved_sites data"""
    if not saved_sites:
        return tile_data
        
    try:
        # Use a thread from the pool for this CPU-intensive task
        def process_tile():
            # Decode the tile
            decoded_tile = mapbox_vector_tile.decode(tile_data)
            
            # Update features with saved status
            if 'sites' in decoded_tile:
                for feature in decoded_tile['sites']['features']:
                    site_id = feature['properties'].get('i')
                    if site_id in saved_sites:
                        feature['properties']['f'] = True
            
            # Re-encode the tile with updated data
            return mapbox_vector_tile.encode(
                {
                    "name": "sites",
                    "features": decoded_tile['sites']['features']
                },
                default_options={"extents": 4096}
            )
            
        # Run in the thread pool
        return await asyncio.get_event_loop().run_in_executor(THREAD_POOL, process_tile)
    except Exception as e:
        logger.error(f"Error applying saved status to tile: {str(e)}", exc_info=True)
        return tile_data

async def _apply_saved_status_to_geojson(geojson_str: str, saved_sites: set) -> str:
    """Apply saved site status to GeoJSON"""
    if not saved_sites:
        return geojson_str
        
    try:
        def process_geojson():
            geojson = json.loads(geojson_str)
            
            # Update features with saved status (using same property name as MVT)
            for feature in geojson.get('features', []):
                site_id = feature['properties'].get('i')
                if site_id in saved_sites:
                    feature['properties']['f'] = True
            
            return json.dumps(geojson)
            
        # Run in the thread pool
        return await asyncio.get_event_loop().run_in_executor(THREAD_POOL, process_geojson)
    except Exception as e:
        logger.error(f"Error applying saved status to GeoJSON: {str(e)}", exc_info=True)
        return geojson_str

async def _get_cached_data(z: int, x: int, y: int, user_id: Optional[int], filters: Optional[Dict[str, Any]], 
                          format: str, db: DBSession) -> Tuple[any, bool, Dict[str, Any]]:
    """Get data from Redis cache or generate it if not cached (supports both MVT and GeoJSON)"""
    
    # Get Redis client
    try:
        redis = await get_redis_client()
    except Exception as e:
        logger.warning(f"Failed to get Redis client: {e}. Caching disabled.")
        redis = None
    logger.info(f"Getting {format} z={z}, x={x}, y={y}, user_id={user_id}, filters={filters}")
    
    # Generate cache key WITHOUT user_id but WITH format
    cache_key = _generate_cache_key(z, x, y, filters, format)
    
    # Check if the data is in Redis cache
    is_cache_hit = False
    processed_filters = None
    data = None
    
    # Try to get from cache first (only if redis is available)
    if redis:
        try:
            cached_data = await redis.get(cache_key)
            if cached_data:
                # Handle bytes response (decode_responses=False in Redis config)
                if isinstance(cached_data, bytes):
                    cached_data = cached_data.decode('utf-8')
                
                # Deserialize the cached data
                cached_dict = json.loads(cached_data)
                data = cached_dict.get('data')
                processed_filters = cached_dict.get('processed_filters')
                
                # For MVT, decode from base64
                if format == "mvt":
                    import base64
                    data = base64.b64decode(data)
                
                logger.info(f"Cache hit for {format} z={z}, x={x}, y={y}")
                is_cache_hit = True
            else:
                logger.info(f"Cache miss for {format} z={z}, x={x}, y={y}")
        except Exception as e:
            logger.warning(f"Redis cache unavailable, falling back to direct generation: {str(e)}")
    
    # If not in cache or Redis unavailable, generate the data
    if not is_cache_hit:
        # Get tile bounds
        tile_bounds = mercantile.bounds(x, y, z)
        min_lon, min_lat, max_lon, max_lat = tile_bounds
        
        try:
            # Use common filter processor to query sites
            filter_processor = SiteFilterProcessor(db)
            
            # Process the filters to extract NLQ entities (only once)
            processed_filters = await filter_processor.process_filters(filters)
            
            # Add tile coordinates to processed_filters
            processed_filters = processed_filters or {}
            processed_filters["z"] = z
            processed_filters["x"] = x
            processed_filters["y"] = y
            
            # Get the limit from processed filters safely, using 500 as a default
            limit = 500
            if processed_filters and "limit" in processed_filters:
                limit = processed_filters["limit"]
                
            # Make the query with proper error handling
            sites = await filter_processor.query_sites(
                processed_filters=processed_filters,
                bounds=(min_lon, min_lat, max_lon, max_lat),
                user_id=None,  # Don't include user-specific saved status in cached data
                limit=limit,
                for_map=True  # Use map-specific sorting
            )
            
            # Generate data based on format
            if format == "mvt":
                data = await _generate_tile(z, x, y, sites)
            else:  # geojson
                data = await _generate_geojson(z, x, y, sites)
            
            # Store in Redis cache with expiry time (only if redis is available)
            if redis:
                try:
                    cache_value = {
                        'processed_filters': processed_filters
                    }
                    
                    # For MVT, encode as base64
                    if format == "mvt":
                        import base64
                        cache_value['data'] = base64.b64encode(data).decode('utf-8')
                    else:
                        cache_value['data'] = data
                        
                    await redis.setex(
                        cache_key,
                        CACHE_TTL,
                        json.dumps(cache_value).encode('utf-8')  # Encode to bytes
                    )
                    logger.info(f"Stored {format} in cache: {cache_key}")
                except Exception as e:
                    logger.warning(f"Could not store {format} in Redis cache: {str(e)}")
                
        except Exception as e:
            logger.error(f"Error generating {format}: {str(e)}", exc_info=True)
            raise
    
    # Always apply saved status for this specific user_id
    if user_id and data:
        # Get tile bounds for the saved sites query
        tile_bounds = mercantile.bounds(x, y, z)
        
        # Get saved sites for this user within the tile bounds
        saved_sites = await _get_user_saved_sites_in_bounds(db, user_id, tile_bounds)
        
        if saved_sites:
            # Apply saved status based on format
            if format == "mvt":
                data = await _apply_saved_status_to_tile(data, saved_sites)
            else:  # geojson
                data = await _apply_saved_status_to_geojson(data, saved_sites)
    
    return data, is_cache_hit, processed_filters

async def handler(form: MapSiteListForm, db: DBSession):
    """Generate Mapbox Vector Tile (MVT) or GeoJSON for map display with Redis caching"""
    try:
        # Get the data from cache or generate it
        data, is_cache_hit, processed_filters = await _get_cached_data(
            form.z, form.x, form.y, form.user_id, form.filters, form.format, db
        )
        
        # Set response headers
        response_headers = {
            "Cache-Control": "public, max-age=3600",
            "X-Cache": "HIT" if is_cache_hit else "MISS"
        }
        
        # Add processed filters as headers if possible
        if processed_filters:
            try:
                compact_filters = {k: v for k, v in processed_filters.items()}
                filters_json = json.dumps(compact_filters)
                
                if len(filters_json) < 4000:
                    response_headers["X-Filters"] = filters_json
            except:
                pass
        
        # Return appropriate response based on format
        if form.format == "mvt":
            return Response(
                content=data,
                media_type="application/x-protobuf",
                headers=response_headers
            )
        else:  # geojson
            return Response(
                content=data,
                media_type="application/json",
                headers=response_headers
            )
            
    except ValueError as e:
        logger.error(f"Validation error generating {form.format}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Invalid parameters for {form.format}: {str(e)}",
            data={
                "filters": processed_filters if 'processed_filters' in locals() else None
            }
        )
    except Exception as e:
        logger.error(f"Error generating {form.format}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error generating map data",
            data=None
        )

if __name__ == "__main__":
    import os
    os.environ["STAGE"] = "dev"

    from common.utils.utils_test import test_handler
    from common.llm.config import initialize_llm_config
    initialize_llm_config()
    
    request = MapSiteListForm(
        user_id=1,
        z=4,
        x=2,
        y=5,
        format="mvt",
        filters={
            # "nlq": "Show sites recruiting for breast cancer trials from pfizer",
            # "conditions": "breast cancer",
            # "recruit_status": "RECRUITING",
            # "conditions": ["cancer"],
            # "sponsors": ["Corcept"],
            # "state": "Illinois",
            # "nct_id": "NCT06906341",
            # "facility_name": "01",            
        }
    )
        
    result = test_handler(handler, request, stage='stg')
    print(result)