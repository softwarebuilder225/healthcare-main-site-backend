from typing import List, Optional
from fastapi import APIRouter, Path, Query, Depends

from common.db.dependencies     import DBSession
from common.auth.dependencies   import OptionalUserContext
from common.cache.route_cache import with_cache, with_cache_invalidation
from common.security import with_rate_limit, no_rate_limit


# Import handlers
from sites.site_list.handler_map_site_list          import handler as handler_map_site_list, MapSiteListForm
from sites.site_list.handler_site_list              import handler as handler_site_list, SiteListForm
from sites.featured_sites.handler_featured_sites    import handler as handler_featured_sites, FeaturedSitesForm

# Create router with prefix and tag
sites_router = APIRouter()


# Site List Tile Route - GET with path parameters
@with_rate_limit(requests=240, window=60)  # 240 requests per minute for map tiles (users pan/zoom frequently)
@sites_router.get("/site_list_map/{z}/{x}/{y}.pbf", summary="Get Vector Tile for Map")
async def get_site_list_mvt(
    user_context: OptionalUserContext,
    db: DBSession,
    z: int = Path(..., ge=0, le=22), 
    x: int = Path(..., ge=0), 
    y: int = Path(..., ge=0),
    nlq                     : Optional[str] = Query(None),
    conditions              : Optional[str] = Query(None),
    sponsors                : Optional[str] = Query(None),
    recruit_status          : Optional[str] = Query(None),
    study_phase             : Optional[str] = Query(None),
    state                   : Optional[str] = Query(None),
    city                    : Optional[str] = Query(None),
    facility_name           : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id                  : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
    site_tags               : Optional[str] = Query(None, description="Filter by site tags (comma-separated)"),
    affiliated_groups       : Optional[str] = Query(None, description="Filter by affiliated groups (comma-separated)"),
    country                 : Optional[str] = Query(None, description="Filter by countries (comma-separated)"),
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
    is_recruiting_any_trial : Optional[bool] = Query(None, description="Only show sites currently recruiting at least one trial (fast, pre-computed)"),
    limit                   : Optional[int] = Query(500, ge=1, le=500)
):
    """
    Get a vector tile for the requested map coordinates

    - **z**: Zoom level
    - **x**: Tile X coordinate
    - **y**: Tile Y coordinate
    - **conditions**: Optional search query
    - **sponsors**: Optional sponsor filter
    - **recruit_status**: Optional trial recruitment status filter
    - **state**: Optional state filter
    - **city**: Optional city filter
    - **facility_name**: Optional facility name filter (partial match)
    - **nct_id**: Optional NCT ID filter (partial match)
    - **site_tags**: Optional site tags filter (comma-separated)
    - **affiliated_groups**: Optional affiliated groups filter (comma-separated)
    - **country**: Optional countries filter (comma-separated)
    - **org_id**: Optional organization ID filter
    - **limit**: Maximum number of results
    """
    # Create simple filters dict from query parameters
    filters = {}
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if study_phase:
        filters["study_phase"] = study_phase
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    if site_tags:
        filters["site_tags"] = [tag.strip() for tag in site_tags.split(',')]
    if affiliated_groups:
        filters["affiliated_groups"] = [g.strip().lower() for g in affiliated_groups.split(',')]
    if country:
        filters["country"] = [c.strip() for c in country.split(',')]
    if org_id:
        filters["org_id"] = org_id
    if is_recruiting_any_trial:
        filters["is_recruiting_any_trial"] = True
    if limit and limit != 10000:
        filters["limit"] = limit

    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None

    form = MapSiteListForm(z=z, x=x, y=y, user_id=user_id, filters=filters if filters else None, format="mvt")
    return await handler_map_site_list(form, db)

# New GeoJSON Route
@with_rate_limit(requests=120, window=60)  # 120 requests per minute for map data (users pan/zoom frequently)
@sites_router.get("/site_list_map/{z}/{x}/{y}.geojson", summary="Get GeoJSON for Map")
async def get_site_list_geojson(
    user_context: OptionalUserContext,
    db: DBSession,
    z: int = Path(..., ge=0, le=22), 
    x: int = Path(..., ge=0), 
    y: int = Path(..., ge=0),
    nlq                     : Optional[str] = Query(None),
    conditions              : Optional[str] = Query(None),
    sponsors                : Optional[str] = Query(None),
    recruit_status          : Optional[str] = Query(None),
    study_phase             : Optional[str] = Query(None),
    state                   : Optional[str] = Query(None),
    city                    : Optional[str] = Query(None),
    facility_name           : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id                  : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
    site_tags               : Optional[str] = Query(None, description="Filter by site tags (comma-separated)"),
    affiliated_groups       : Optional[str] = Query(None, description="Filter by affiliated groups (comma-separated)"),
    country                 : Optional[str] = Query(None, description="Filter by countries (comma-separated)"),
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
    is_recruiting_any_trial : Optional[bool] = Query(None, description="Only show sites currently recruiting at least one trial (fast, pre-computed)"),
    limit                   : Optional[int] = Query(500, ge=1, le=500)
):
    """
    Get GeoJSON for the requested map coordinates

    - **z**: Zoom level
    - **x**: Tile X coordinate
    - **y**: Tile Y coordinate
    - **conditions**: Optional search query
    - **sponsors**: Optional sponsor filter
    - **recruit_status**: Optional trial recruitment status filter
    - **state**: Optional state filter
    - **city**: Optional city filter
    - **facility_name**: Optional facility name filter (partial match)
    - **nct_id**: Optional NCT ID filter (partial match)
    - **site_tags**: Optional site tags filter (comma-separated)
    - **affiliated_groups**: Optional affiliated groups filter (comma-separated)
    - **country**: Optional countries filter (comma-separated)
    - **org_id**: Optional organization ID filter
    - **limit**: Maximum number of results
    """
    # Create simple filters dict from query parameters
    filters = {}
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if study_phase:
        filters["study_phase"] = study_phase
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    if site_tags:
        filters["site_tags"] = [tag.strip() for tag in site_tags.split(',')]
    if affiliated_groups:
        filters["affiliated_groups"] = [g.strip().lower() for g in affiliated_groups.split(',')]
    if country:
        filters["country"] = [c.strip() for c in country.split(',')]
    if org_id:
        filters["org_id"] = org_id
    if is_recruiting_any_trial:
        filters["is_recruiting_any_trial"] = True
    if limit and limit != 10000:
        filters["limit"] = limit

    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None

    form = MapSiteListForm(z=z, x=x, y=y, user_id=user_id, filters=filters if filters else None, format="geojson")
    return await handler_map_site_list(form, db)


@with_rate_limit(requests=10, window=60)  # 10 requests per minute (20 for authenticated)
@sites_router.get("/site_list_table", summary="Get Paginated Site List")
@with_cache(key="site_list/table", invalidation_keys=["user_id"], ttl=36000)  # 10 hours cache, keyed per-user so is_saved is always correct
async def get_site_list_table(
    user_context            : OptionalUserContext,
    db                      : DBSession,
    nlq                     : Optional[str] = Query(None, description="Natural language query for filtering sites"),
    conditions              : Optional[List[str]] = Query(None, description="List of medical conditions to filter by"),
    sponsors                : Optional[List[str]] = Query(None, description="List of sponsors to filter by"),
    recruit_status          : Optional[str] = Query(None, description="Trial recruitment status to filter by"),
    state                   : Optional[str] = Query(None, description="State/province to filter by"),
    city                    : Optional[str] = Query(None, description="City to filter by"),
    zip                     : Optional[str] = Query(None, description="ZIP/postal code to filter by"),
    country                 : Optional[str] = Query(None, description="Filter by countries (comma-separated)"),
    facility_name           : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id                  : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
    site_tags               : Optional[List[str]] = Query(None, description="Filter by site tags (any of these tags)"),
    affiliated_groups       : Optional[str] = Query(None, description="Filter by affiliated groups (comma-separated)"),
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
    profile_id              : Optional[str] = Query(None, description="Filter by site profile ID (exact match)"),
    kitsa_id                : Optional[str] = Query(None, description="Filter by Kitsa ID (exact match)"),
    is_recruiting_any_trial : Optional[bool] = Query(None, description="Only show sites currently recruiting at least one trial (fast, pre-computed)"),
    page                    : int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit                   : int = Query(20, ge=1, le=100, description="Number of results per page"),
    sort_by                 : Optional[str] = Query("name", description="Field to sort by"),
    sort_dir                : Optional[str] = Query("asc", description="Sort direction (asc or desc)"),

    # Bounds parameters commented out - List view will not use map bounds (only for map view)
    # Keeping them commented for potential future use
    # west                    : Optional[float] = Query(None, description="Western longitude boundary"),
    # south                   : Optional[float] = Query(None, description="Southern latitude boundary"),
    # east                    : Optional[float] = Query(None, description="Eastern longitude boundary"),
    # north                   : Optional[float] = Query(None, description="Northern latitude boundary")
):
    """
    Get a paginated list of sites with filtering options.
    
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **state/city/zip/country**: Location filters (country accepts a list of values)
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    - **site_tags**: Filter by site tags (matches if site has any of these tags)
    - **affiliated_groups**: Filter by affiliated groups (matches if site has any of these groups)
    - **org_id**: Filter by organization ID (shows sites associated with this organization)
    - **is_recruiting_any_trial**: Fast filter — only return sites with recruiting_trials_count > 0
    - **page/limit**: Pagination controls
    - **sort_by/sort_dir**: Sorting controls
    - **west/south/east/north**: Map bounds for geographic filtering ( Not used any more)
    """
    # Build filters from query parameters
    filters = {}
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if state:
        filters["state"] = state
    if city:
        filters["city"] = city
    if zip:
        filters["zip"] = zip
    if country:
        filters["country"] = [c.strip() for c in country.split(',')]
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    if site_tags:
        filters["site_tags"] = site_tags
    if affiliated_groups:
        filters["affiliated_groups"] = [g.strip().lower() for g in affiliated_groups.split(',')]
    if org_id:
        filters["org_id"] = org_id
    if profile_id:
        filters["profile_id"] = profile_id
    if kitsa_id:
        filters["kitsa_id"] = kitsa_id
    if is_recruiting_any_trial:
        filters["is_recruiting_any_trial"] = True
    
    # Bounds parameters are commented out in function signature..If re-enabled in future, uncomment this logic:
    # bounds = None
    # if all(coord is not None for coord in [west, south, east, north]):
    #     bounds = (west, south, east, north)
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
    # Create the request form (bounds not used for list view)
    form = SiteListForm(
        user_id=user_id,
        filters=filters if filters else None,
        # bounds=bounds,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    # Call the handler
    return await handler_site_list(form, db)


# Featured Sites Route
@with_rate_limit(requests=15, window=60)  # 15 requests per minute (30 for authenticated)
@sites_router.get("/featured_sites", summary="Get Featured Sites")
async def get_featured_sites(
    user_context    : OptionalUserContext,
    db              : DBSession,
    feature_type    : Optional[str] = Query(None, description="Type of featured site (standard, spotlight, partner, etc.)"),
    is_active       : Optional[bool] = Query(True, description="Whether to return only active featured sites"),
    page            : int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit           : int = Query(10, ge=1, le=50, description="Number of results per page"),
    sort_by         : Optional[str] = Query("display_order", description="Field to sort by"),
    sort_dir        : Optional[str] = Query("asc", description="Sort direction (asc or desc)")
):
    """
    Get a list of featured sites with optional filtering by feature type and active status.
    
    - **feature_type**: Optional filter for specific feature types (standard, spotlight, partner)
    - **is_active**: Whether to return only active featured sites
    - **page/limit**: Pagination controls
    - **sort_by/sort_dir**: Sorting controls (defaults to display_order ascending)
    """
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
    # Create the request form
    form = FeaturedSitesForm(
        user_id=user_id,
        feature_type=feature_type,
        is_active=is_active,
        pagination = {
            "page"      : page,
            "limit"     : limit,
            "sort_by"   : sort_by,
            "sort_dir"  : sort_dir
        }
    )
    
    # Call the handler
    return await handler_featured_sites(form, db)
