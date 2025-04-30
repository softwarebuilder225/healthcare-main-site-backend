from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id


from common.models.api_models    import StandardResponse, ResponseStatus


# Import handlers
from map.site_list.handler_map_site_list import handler as handler_map_site_list, MapSiteListForm
from map.site_info.handler_map_site_info import handler as handler_map_site_info, MapSiteInfoForm

# Create router with prefix and tag
map_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]


# Site List Tile Route - GET with path parameters
@map_router.get("/site_list/{z}/{x}/{y}.pbf", summary="Get Vector Tile for Map")
async def site_list(
    user_id: UserID,
    db: DBSession,
    z: int = Path(..., ge=0, le=22), 
    x: int = Path(..., ge=0), 
    y: int = Path(..., ge=0),
    nlq         : Optional[str] = Query(None),
    conditions  : Optional[str] = Query(None),
    study_phase : Optional[str] = Query(None),
    state       : Optional[str] = Query(None),
    city        : Optional[str] = Query(None),
    limit       : Optional[int] = Query(10000, ge=1, le=10000)
):
    """
    Get a vector tile for the requested map coordinates
    
    - **z**: Zoom level
    - **x**: Tile X coordinate
    - **y**: Tile Y coordinate
    - **conditions**: Optional search query
    - **state**: Optional state filter
    - **city**: Optional city filter
    - **limit**: Maximum number of results
    """
    # Create simple filters dict from query parameters
    filters = {}
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if study_phase:
        filters["study_phase"] = study_phase
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if limit and limit != 10000:
        filters["limit"] = limit
        
    form = MapSiteListForm(z=z, x=x, y=y, user_id=user_id, filters=filters if filters else None)
    return await handler_map_site_list(form, db)


# Site Info Route
@map_router.get("/site_info", summary="Get Main Site Card Info")
async def site_info(request: MapSiteInfoForm):
    """
    Find all information for a site to be displayed on the main site card when the site is clicked on the map.
    - **kitsa_id**: Kitsa ID of the Site
    """
    return await handler_map_site_info(request)
