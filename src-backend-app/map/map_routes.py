from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id


from common.models.api_models    import StandardResponse, ResponseStatus


# Import handlers
from map.site_list.handler_map_site_list import handler as handler_map_site_list, MapSiteListForm
from map.site_list.handler_site_list     import handler as handler_site_list, SiteListForm

from map.site_info.handler_map_site_info import handler as handler_map_site_info, MapSiteInfoForm

# Create router with prefix and tag
map_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]


# Site List Tile Route - GET with path parameters
@map_router.get("/site_list/{z}/{x}/{y}.pbf", summary="Get Vector Tile for Map")
async def get_site_list(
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


@map_router.get("/site_list_table", summary="Get Paginated Site List")
async def get_site_list_table(
    user_id: UserID,
    db: DBSession,
    nlq: Optional[str] = Query(None, description="Natural language query for filtering sites"),
    conditions: Optional[List[str]] = Query(None, description="List of medical conditions to filter by"),
    sponsors: Optional[List[str]] = Query(None, description="List of sponsors to filter by"),
    state: Optional[str] = Query(None, description="State/province to filter by"),
    city: Optional[str] = Query(None, description="City to filter by"),
    zip: Optional[str] = Query(None, description="ZIP/postal code to filter by"),
    country: Optional[str] = Query(None, description="Country to filter by"),
    recruitment_status: Optional[str] = Query(None, description="Recruitment status to filter by"),
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page"),
    sort_by: Optional[str] = Query("name", description="Field to sort by"),
    sort_dir: Optional[str] = Query("asc", description="Sort direction (asc or desc)"),
    z: Optional[int] = Query(None, ge=0, le=22, description="Optional map zoom level"),
    x: Optional[int] = Query(None, ge=0, description="Optional map tile X coordinate"),
    y: Optional[int] = Query(None, ge=0, description="Optional map tile Y coordinate")
):
    """
    Get a paginated list of sites with filtering options.
    
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **state/city/zip/country**: Location filters
    - **recruitment_status**: Filter by site recruitment status
    - **page/limit**: Pagination controls
    - **sort_by/sort_dir**: Sorting controls
    - **z/x/y**: Optional map tile coordinates for geographic filtering
    """
    # Build filters from query parameters
    filters = {}
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if zip:
        filters["zip"] = zip
    if country:
        filters["country"] = country
    if recruitment_status:
        filters["recruitment_status"] = recruitment_status
    
    # Create the request form
    form = SiteListForm(
        user_id=user_id,
        filters=filters if filters else None,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        },
        z=z,
        x=x,
        y=y
    )
    
    # Call the handler
    return await handler_site_list(form, db)




# Site Info Route
@map_router.get("/site_info", summary="Get Main Site Card Info")
async def site_info(request: MapSiteInfoForm):
    """
    Find all information for a site to be displayed on the main site card when the site is clicked on the map.
    - **kitsa_id**: Kitsa ID of the Site
    """
    return await handler_map_site_info(request)