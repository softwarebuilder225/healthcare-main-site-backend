from typing import List, Optional
from fastapi import APIRouter, Path, Query, Depends

from common.db.dependencies     import DBSession
from common.auth.dependencies   import OptionalUserContext
from common.cache.route_cache import with_cache, with_cache_invalidation
from common.security import with_rate_limit, no_rate_limit


# Import handlers
from sites.site_list.handler_map_site_list          import handler as handler_map_site_list, MapSiteListForm
from sites.site_list.handler_site_list              import handler as handler_site_list, SiteListForm
from sites.detail.handler_site_detail_site_info     import handler as handler_site_detail, SiteDetailRequest
from sites.detail.handler_site_detail_site_qa       import handler as handler_site_detail_site_qa, SiteDataDisplayRequest
from sites.detail.handler_site_detail_trials_info   import handler as handler_site_detail_trials, SiteDetailTrialsRequest
from sites.detail.handler_site_simplified_detail    import handler as handler_site_simplified_detail, SiteSimplifiedDetailRequest
from sites.detail.handler_site_profile_id           import handler as handler_site_profile_id, SiteProfileIdRequest
from sites.featured_sites.handler_featured_sites    import handler as handler_featured_sites, FeaturedSitesForm
from sites.photos.handler_upload_site_photo         import handler as handler_upload_site_photo, SitePhotoUploadForm, parse_site_photo_upload_form
from sites.photos.handler_delete_site_photo         import handler as handler_delete_site_photo, SitePhotoDeleteRequest, delete_all_site_photos_handler, SitePhotosDeleteAllRequest
from sites.photos.handler_list_site_photos          import handler as handler_list_site_photos, SitePhotosListRequest
from sites.detail.handler_site_detail_team_members  import handler as handler_site_detail_team_members, SiteMembersDetailForm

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
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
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
    if org_id:
        filters["org_id"] = org_id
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
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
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
    if org_id:
        filters["org_id"] = org_id
    if limit and limit != 10000:
        filters["limit"] = limit
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
        
    form = MapSiteListForm(z=z, x=x, y=y, user_id=user_id, filters=filters if filters else None, format="geojson")
    return await handler_map_site_list(form, db)


@with_rate_limit(requests=10, window=60)  # 10 requests per minute (20 for authenticated)
@sites_router.get("/site_list_table", summary="Get Paginated Site List")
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
    country                 : Optional[str] = Query(None, description="Country to filter by"),
    facility_name           : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id                  : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
    site_tags               : Optional[List[str]] = Query(None, description="Filter by site tags (any of these tags)"),
    org_id                  : Optional[int] = Query(None, description="Filter by organization ID"),
    page                    : int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit                   : int = Query(20, ge=1, le=100, description="Number of results per page"),
    sort_by                 : Optional[str] = Query("name", description="Field to sort by"),
    sort_dir                : Optional[str] = Query("asc", description="Sort direction (asc or desc)"),
    west                    : Optional[float] = Query(None, description="Western longitude boundary"),
    south                   : Optional[float] = Query(None, description="Southern latitude boundary"),
    east                    : Optional[float] = Query(None, description="Eastern longitude boundary"),
    north                   : Optional[float] = Query(None, description="Northern latitude boundary")
):
    """
    Get a paginated list of sites with filtering options.
    
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **state/city/zip/country**: Location filters
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    - **site_tags**: Filter by site tags (matches if site has any of these tags)
    - **org_id**: Filter by organization ID (shows sites associated with this organization)
    - **page/limit**: Pagination controls
    - **sort_by/sort_dir**: Sorting controls
    - **west/south/east/north**: Map bounds for geographic filtering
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
        filters["country"] = country
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    if site_tags:
        filters["site_tags"] = site_tags
    if org_id:
        filters["org_id"] = org_id
    
    # Create bounds if all coordinates are provided
    bounds = None
    if all(coord is not None for coord in [west, south, east, north]):
        bounds = (west, south, east, north)
    
    # Extract user ID from context (may be None for unauthenticated users)
    user_id = user_context["user_id"] if user_context else None
    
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
        bounds=bounds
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


# Site Detail Info Route
@with_cache(key="site_detail/info", invalidation_keys=["profile_id"])
@with_rate_limit(requests=100, window=60)  # 100 requests per minute - users browse multiple sites rapidly
@sites_router.get("/detail/info", summary="Get Detailed Site Information")
async def site_detail_info(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to retrieve details for")
):
    """
    Get comprehensive information about a specific site including locations, capabilities,
    staff, operational info, and statistics (without clinical trials).
    
    - **profile_id**: The Profile ID of the site to retrieve detailed information for
    """
    request = SiteDetailRequest(profile_id=profile_id)
    return await handler_site_detail(request, db)

@with_cache(key="site_detail/team_members", invalidation_keys=["profile_id"])
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@sites_router.get("/detail/team_members/{profile_id}", summary="Get Team members of the Site")
async def site_detail_team_members(
    db: DBSession,
    profile_id: str,
    user_context: OptionalUserContext,
):
    """
    Get all the team members of the given Site

    - **profile_id**: The Profile ID of the site to retrieve all the team members for
    """
    request = SiteMembersDetailForm(
        profile_id=profile_id,
        user_id=user_context["user_id"] if user_context else None
    )
    return await handler_site_detail_team_members(request, db)

# Site Q&A Data Route
@with_cache(key="site_detail/qa", invalidation_keys=["profile_id"])
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@sites_router.get("/detail/qa", summary="Get Site Question/Answer Data")
async def site_detail_qa(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to retrieve Q&A data for")
):
    """
    Get question and answer data for a specific site in a simple key-value format.
    
    This endpoint retrieves site data from the SiteDataAnswerRegistry, prioritizing values from
    different sources (override > public > ctgov > google > ai) and returning them as a simple
    dictionary of question_name: value pairs.
    
    - **profile_id**: The Profile ID of the site to retrieve Q&A data for
    
    Returns:
    ```json
    {
        "answers": {
            "year_established": 1995,
            "site_overview": "Leading research center",
            "therapeutic_areas_primary": ["Oncology", "Cardiology"],
            "languages_spoken": {
                "standard": ["English", "Spanish"],
                "custom": ["American Sign Language"]
            }
        }
    }
    ```
    
    Note: Standard values are returned as labels (human-readable) instead of value codes.
    """
    request = SiteDataDisplayRequest(profile_id=profile_id)
    return await handler_site_detail_site_qa(request, db)


# Site Photo Management Routes
@with_cache_invalidation(keys=["site_detail/info", "site_detail/photos"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=20, window=60)  # 20 uploads per minute
@sites_router.post("/photos/upload", summary="Upload Site Photos")
async def upload_site_photos(
    db: DBSession,
    photo_data: SitePhotoUploadForm = Depends(parse_site_photo_upload_form)
):
    """
    Upload photos for a site. Maximum of 10 photos total per site.
    
    - **profile_id**: The Profile ID of the site to upload photos for
    - **photos**: Dictionary of photo_id (1-10) to photo information and files
    
    Features:
    - Upload up to 10 photos per request (respecting total site limit)
    - Only one photo can be marked as primary per request
    - If no photo is marked primary and site has no existing primary, photo_id 1 becomes primary
    - If photo_id 1 doesn't exist, the lowest photo_id becomes primary
    - Each photo supports title, description, and primary flag
    - Replaces existing photos with same photo_id
    - Atomic operation - all photos upload or none do
    
    Supports JPG, PNG, and WebP formats. Images are processed and stored in multiple sizes.
    """
    return await handler_upload_site_photo(photo_data, db)


@with_cache(key="site_detail/photos", invalidation_keys=["profile_id"])
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@sites_router.get("/photos", summary="List Site Photos")
async def list_site_photos(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to list photos for")
):
    """
    List all photos for a site.
    
    - **profile_id**: The Profile ID of the site to list photos for
    
    Returns photos ordered by primary status first, then by upload date (newest first).
    """
    request = SitePhotosListRequest(profile_id=profile_id)
    return await handler_list_site_photos(request, db)


@with_cache_invalidation(keys=["site_detail/info", "site_detail/photos"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=20, window=60)  # 20 deletions per minute
@sites_router.delete("/photos/{photo_id}", summary="Delete Site Photo")
async def delete_site_photo(
    db: DBSession,
    photo_id: int = Path(..., description="Photo ID to delete"),
    profile_id: str = Query(..., description="Profile ID of the Site that owns the photo")
):
    """
    Delete a specific site photo.
    
    - **photo_id**: The ID of the photo to delete
    - **profile_id**: The Profile ID of the site that owns the photo
    
    This will mark the photo as inactive and remove the files from S3 storage.
    """
    request = SitePhotoDeleteRequest(profile_id=profile_id, photo_id=photo_id)
    return await handler_delete_site_photo(request, db)


@with_cache_invalidation(keys=["site_detail/info", "site_detail/photos"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=20, window=60)  # 20 deletions per minute
@sites_router.delete("/photos", summary="Delete All Site Photos")
async def delete_all_site_photos(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to delete all photos for")
):
    """
    Delete all photos for a site.
    
    - **profile_id**: The Profile ID of the site to delete all photos for
    
    This will delete all photo records and remove all files from S3 storage.
    """
    request = SitePhotosDeleteAllRequest(profile_id=profile_id)
    return await delete_all_site_photos_handler(request, db)


# Site Detail Trials Route
@with_cache(key="site_detail/trials", invalidation_keys=["profile_id"])
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@sites_router.get("/detail/trials", summary="Get Detailed Site Trials Information")
async def site_detail_trials(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to retrieve trials for"),
    page: int = Query(0, ge=0, description="Page number for clinical trials (0-indexed)"),
    limit: int = Query(10, ge=1, le=100, description="Number of trials per page"),
    sort_by: str = Query("start_date", description="Field to sort trials by (start_date, completion_date, phase, overall_status, title, recruitment_status)"),
    sort_dir: str = Query("desc", description="Sort direction (asc or desc)"),
    nct_id: Optional[str] = Query(None, description="Filter trials by specific NCT ID"),
    show_visible: Optional[bool] = Query(None, description="Filter by visibility: True=show only visible trials, False=show only hidden trials, None=show all trials")
):
    """
    Get detailed clinical trials information for a specific site with comprehensive trial data
    including investigators, contacts, conditions, and sponsors.
    
    This endpoint returns trials associated with the site based on visibility filtering:
    - Auto-mapped trials from ClinicalTrials.gov
    - User-added trials with visibility filtering based on show_visible parameter
    
    - **profile_id**: The Profile ID of the site to retrieve trials for
    - **page**: Page number for clinical trials pagination (0-indexed)
    - **limit**: Number of clinical trials per page (1-100)
    - **sort_by**: Field to sort trials by (start_date, completion_date, phase, overall_status, title, recruitment_status)
    - **sort_dir**: Sort direction for trials (asc or desc)
    - **nct_id**: Optional filter to return only trials matching a specific NCT ID
    - **show_visible**: Filter by visibility: True=show only visible trials, False=show only hidden trials, None=show all trials
    """
    request = SiteDetailTrialsRequest(
        profile_id=profile_id,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        },
        nct_id=nct_id,
        show_visible=show_visible
    )
    return await handler_site_detail_trials(request, db)


@with_cache(key="site_detail/simplified", invalidation_keys=["profile_id"])
@with_rate_limit(requests=20, window=60)  # 20 requests per minute
@sites_router.get("/simplified_detail", summary="Get Simplified Site Information")
async def site_simplified_detail(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the Site to retrieve details for")
):
    """
    Get simplified information about a specific site including locations.
    
    - **profile_id**: The Profile ID of the site to retrieve simplified site information for
    """
    request = SiteSimplifiedDetailRequest(profile_id=profile_id)
    return await handler_site_simplified_detail(request, db)


# New Site Profile ID Route
@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@sites_router.get("/profile_id", summary="Get Site Profile ID from Site ID")
async def get_site_profile_id(
    db: DBSession,
    site_id: int = Query(..., description="Site ID to get profile ID for")
):
    """
    Get the profile ID for a site using its numeric site ID.
    
    - **site_id**: The numeric site ID to get the profile ID for
    
    Returns the profile_id and kitsa_id for the requested site.
    """
    request = SiteProfileIdRequest(site_id=site_id)
    return await handler_site_profile_id(request, db)