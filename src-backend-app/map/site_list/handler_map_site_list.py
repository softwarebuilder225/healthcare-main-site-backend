import logging
import mercantile
import mapbox_vector_tile
import math

from fastapi            import Depends, Path, HTTPException, Query, Response
from typing             import List, Dict, Any, Optional
from pydantic           import BaseModel, Field
from shapely.geometry   import Point

from common.db.dependencies                 import DBSession
from common.models.api_models               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site    import KitsaSite, KitsaSiteNameLocation

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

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
            
        lon, lat = float(site.longitude), float(site.latitude)
        x_tile_pos, y_tile_pos = _lon_lat_to_tile_pixel(lon, lat, x, y, z)
        
        feature = {
            "geometry": Point(x_tile_pos, y_tile_pos),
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
    
    # Create the layer with "name" at the top level
    layer = {
        "name": "sites",
        "features": features
    }
    
    default_options = {
        "quantize_bounds": [0, 0, 4096, 4096]
    }
    
    # Pass a single layer to encode instead of a dictionary of layers
    tile_data = mapbox_vector_tile.encode(layer, default_options=default_options)
    
    return tile_data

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

def _lon_lat_to_tile_pixel(lon: float, lat: float, tile_x: int, tile_y: int, zoom: int) -> tuple:
    """Convert longitude/latitude to pixel coordinates within a tile"""
    x_mercator = (lon + 180.0) / 360.0
    y_mercator = (1.0 - math.log(math.tan(math.radians(lat)) + 1.0 / math.cos(math.radians(lat))) / math.pi) / 2.0
    
    scale = 1 << zoom
    tile_size = 4096  # MVT standard is 4096 pixels per tile
    
    x_pixel = int((x_mercator * scale - tile_x) * tile_size)
    y_pixel = int((y_mercator * scale - tile_y) * tile_size)
    
    return (x_pixel, y_pixel)



async def handler(form: MapSiteListForm, db: DBSession):
    """Generate a Mapbox Vector Tile (MVT) for map display"""
    try:
        sites = await _query_sites(db, form.z, form.x, form.y, form.filters)
        tile_data = await _generate_tile(form.z, form.x, form.y, sites)
        
        # For successful vector tile generation, return binary data with appropriate headers
        return Response(
            content=tile_data,
            media_type="application/x-protobuf",
            headers={
                "Content-Encoding": "gzip",
                "Cache-Control": "public, max-age=3600"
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