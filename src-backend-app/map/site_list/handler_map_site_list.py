import logging
import mercantile
import mapbox_vector_tile
import math
import hashlib
import json
from functools import lru_cache
import asyncio
from datetime import datetime, timedelta

from fastapi            import Depends, Path, HTTPException, Query, Response
from typing             import List, Dict, Any, Optional, Tuple
from pydantic           import BaseModel, Field
from shapely.geometry   import Point

from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site    import KitsaSite, KitsaSiteNameLocation

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Cache to store generated tiles
# Key: hash of tile coordinates and filters, Value: (tile_data, expiry_time)
TILE_CACHE = {}
CACHE_TTL = 3600  # Cache lifetime in seconds (1 hour)
MAX_CACHE_SIZE = 1000  # Maximum number of tiles to cache

# Single Pydantic model for all Site List requests
class MapSiteListForm(BaseModel):
    z: int = Field(..., ge=0, le=22 , description="Zoom level for the map tile")
    x: int = Field(..., ge=0        , description="X coordinate of the map tile")
    y: int = Field(..., ge=0        , description="Y coordinate of the map tile")
    filters: Optional[Dict[str, Any]] = Field(default=None, description="Filters to apply to the site list")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "z": 10,
                "x": 512,
                "y": 512,
                "filters": {
                    "nlq": "find sites for breast cancer", 
                    "conditions": ["example_condition_1"],
                    "state": "CA",
                    "city": "San Francisco",
                    "limit": 1000
                }
            }
        }
    }

async def _generate_tile(z: int, x: int, y: int, sites):
    """Generate vector tiles from site data"""
    features = []
    
    for site in sites:
        if site.latitude is None or site.longitude is None:
            continue
            
        # Important: Create a proper GeoJSON Point geometry
        # This is the key fix - use the proper GeoJSON format expected by mapbox_vector_tile
        # DO NOT convert to tile coordinates manually - let the library handle it
        feature = {
            "geometry": {
                "type": "Point",
                "coordinates": [float(site.longitude), float(site.latitude)]
            },
            "properties": {
                "id": site.id,
                "kitsa_id": site.kitsa_id,
                "name": site.name,
                "address": site.address,
                "city": site.city,
                "state": site.state,
                "zip": site.zip
            }
        }
        features.append(feature)
    
    # Define the extent of the tile
    extent = 4096
    
    # Create the layer with "name" at the top level
    layer = {
        "name": "sites",
        "features": features
    }
    
    # This is critical - tell mapbox_vector_tile that we're providing geographic coordinates
    # and let it handle the conversion to tile coordinates
    tile_data = mapbox_vector_tile.encode(
        layer,
        quantize_bounds=mercantile.bounds(x, y, z),
        extents=extent
    )
    
    return tile_data

# You don't need the _lon_lat_to_tile_pixel function anymore!
# Delete it because it's causing the problems

async def _query_sites(db: DBSession, z: int, x: int, y: int, filters: Optional[Dict[str, Any]] = None):
    """Query sites with filtering support"""
    tile_bounds = mercantile.bounds(x, y, z)
    min_lon, min_lat, max_lon, max_lat = tile_bounds
    
    # Use select statement instead of query
    from sqlalchemy import select
    
    stmt = (
        select(
            KitsaSite.kitsa_id,
            KitsaSiteNameLocation.id,
            KitsaSiteNameLocation.name,
            KitsaSiteNameLocation.address,
            KitsaSiteNameLocation.city,
            KitsaSiteNameLocation.state,
            KitsaSiteNameLocation.zip,
            KitsaSiteNameLocation.latitude,
            KitsaSiteNameLocation.longitude
        )
        .join(KitsaSiteNameLocation, KitsaSite.id == KitsaSiteNameLocation.site_id)
        .filter(
            KitsaSiteNameLocation.latitude >= min_lat,
            KitsaSiteNameLocation.latitude <= max_lat,
            KitsaSiteNameLocation.longitude >= min_lon,
            KitsaSiteNameLocation.longitude <= max_lon
        )
    )
    
    if filters:
        if filters.get("state"):
            stmt = stmt.filter(KitsaSiteNameLocation.state == filters["state"])
        
        if filters.get("city"):
            stmt = stmt.filter(KitsaSiteNameLocation.city == filters["city"])
        
        if filters.get("conditions"):
            for condition in filters["conditions"]:
                logger.info(f"NOT IMPLEMENTED: Filtering by condition: {condition}")
                pass

        if filters.get("nlq"):
            logger.info(f"NOT IMPLEMENTED: Filtering by nlq: {filters['nlq']}")
            pass

    limit = filters.get("limit", 10000) if filters else 10000
    if limit:
        logger.info(f"Limiting results to {limit}")
        stmt = stmt.limit(limit)
    
    # Execute the query asynchronously
    result = await db.execute(stmt)
    return result.all()

def _generate_cache_key(z: int, x: int, y: int, filters: Optional[Dict[str, Any]]) -> str:
    """Generate a unique cache key based on tile coordinates and filters"""
    # Convert filters to a consistent string representation
    filters_str = json.dumps(filters, sort_keys=True) if filters else ""
    # Combine with tile coordinates
    key_data = f"{z}:{x}:{y}:{filters_str}"
    # Create a hash for the cache key
    return hashlib.md5(key_data.encode()).hexdigest()

def _clean_expired_cache():
    """Remove expired entries from the cache"""
    now = datetime.now()
    expired_keys = [k for k, (_, expiry) in TILE_CACHE.items() if expiry < now]
    for key in expired_keys:
        del TILE_CACHE[key]
    
    # If cache is too large, remove oldest entries
    if len(TILE_CACHE) > MAX_CACHE_SIZE:
        # Sort by expiry time (oldest first)
        sorted_keys = sorted(TILE_CACHE.keys(), key=lambda k: TILE_CACHE[k][1])
        # Remove oldest entries until we're back to the maximum size
        for key in sorted_keys[:len(TILE_CACHE) - MAX_CACHE_SIZE]:
            del TILE_CACHE[key]

async def _get_cached_tile(z: int, x: int, y: int, filters: Optional[Dict[str, Any]], db: DBSession) -> bytes:
    """Get a tile from cache or generate it if not cached"""
    cache_key = _generate_cache_key(z, x, y, filters)
    
    # Clean expired cache entries periodically
    if len(TILE_CACHE) % 100 == 0:  # Clean every 100 requests
        _clean_expired_cache()
    
    # Check if the tile is in the cache and not expired
    now = datetime.now()
    if cache_key in TILE_CACHE:
        tile_data, expiry = TILE_CACHE[cache_key]
        if expiry > now:
            logger.info(f"Cache hit for tile z={z}, x={x}, y={y}")
            return tile_data
    
    # If not in cache or expired, generate the tile
    logger.info(f"Cache miss for tile z={z}, x={x}, y={y}, generating...")
    sites = await _query_sites(db, z, x, y, filters)
    tile_data = await _generate_tile(z, x, y, sites)
    
    # Store in cache with expiry time
    expiry_time = now + timedelta(seconds=CACHE_TTL)
    TILE_CACHE[cache_key] = (tile_data, expiry_time)
    
    return tile_data

async def handler(form: MapSiteListForm, db: DBSession):
    """Generate a Mapbox Vector Tile (MVT) for map display with caching"""
    try:
        # Get the tile from cache or generate it
        tile_data = await _get_cached_tile(form.z, form.x, form.y, form.filters, db)
        
        # For successful vector tile generation, return binary data with appropriate headers
        return Response(
            content=tile_data,
            media_type="application/x-protobuf",
            headers={
                "Cache-Control": "public, max-age=3600",
                "X-Cache": "HIT" if _generate_cache_key(form.z, form.x, form.y, form.filters) in TILE_CACHE else "MISS"
            }
        )
    except ValueError as e:
        # For validation errors, return a StandardResponse
        logger.error(f"Validation error generating tile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Invalid parameters for vector tile: {str(e)}",
            data=None
        )
    except Exception as e:
        # For unexpected errors, return a StandardResponse
        logger.error(f"Error generating tile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Error generating map tile",
            data=None
        )



if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = MapSiteListForm(
        z=10,
        x=512,
        y=512,
    )
        
    result = test_handler(handler, request, stage='dev')
    print(result)