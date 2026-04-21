import logging
from fastapi import APIRouter, Depends, Request, Query, UploadFile, File
from fastapi import APIRouter, Query, Depends
from typing import List
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext, OrgAdminContext, OrgViewerContext, OptionalUserContext
from common.cache.route_cache   import with_cache, with_cache_invalidation, with_redirect_cache, add_cache_for_entities, invalidate_cache_for_entities
from common.cache.redis_config  import get_redis_client
from common.security            import with_rate_limit

logger = logging.getLogger(__name__)



# -----------------------
# PROFILE - ORGANIZATION
# -----------------------

from profiles.org.info.handler_profile_org_get_info                             import handler as handler_get_org_info, OrgDetailRequest
from profiles.org.info.handler_profile_org_get_profile_id                       import handler as handler_get_org_profile_id, OrgProfileIdRequest
from profiles.org.info.handler_profile_org_get_simplified_detail                import handler as handler_get_org_simplified_detail, OrgSimplifiedDetailRequest
from profiles.org.info.handler_profile_org_update_contact                       import handler as handler_profile_org_update_contact, UpdateOrgContactForm
from profiles.org.info.handler_profile_org_update_info                          import handler as handler_profile_org_update_info, UpdateOrgInfoForm
from profiles.org.info.handler_profile_org_update_location                      import handler as handler_profile_org_update_location, UpdateOrgLocationForm
from profiles.org.info.handler_profile_org_update_profile_id                    import handler as handler_profile_org_update_profile_id, UpdateOrgProfileForm

from sites.site_list.handler_site_list                                          import handler as handler_site_list, SiteListForm
from curation.update.handler_curation_toggle_org_site_is_public                 import handler as handler_toggle_org_site_is_public, ToggleOrgSiteIsPublicForm

from profiles.org.photos.handler_profile_org_get_photos                         import handler as handler_get_org_photos, OrgPhotosListRequest
from profiles.org.photos.handler_profile_org_photo_delete                       import handler as handler_delete_org_photo, delete_all_org_photos_handler, OrgPhotoDeleteRequest, OrgPhotosDeleteAllRequest
from profiles.org.photos.handler_profile_org_photo_upload                       import handler as handler_upload_org_photo, parse_org_photo_upload_form

from profiles.org.profile_photo.handler_profile_org_get_profile_photo           import handler as handler_get_org_profile_photo, OrgProfilePhotosListRequest
from profiles.org.profile_photo.handler_profile_org_profile_photo_delete        import handler as handler_delete_org_profile_photo, OrgProfilePhotosDeleteRequest
from profiles.org.profile_photo.handler_profile_org_profile_photo_upload        import handler as handler_update_org_profile_photo_upload, parse_org_profile_photo_upload_form

from profiles.org.qa.handler_profile_org_get_qa                                 import handler as handler_get_org_qa, OrgDataDisplayRequest
from profiles.org.qa.handler_profile_org_get_qa_def                             import handler as handler_profile_org_get_qa_definitions, QuestionDefinitionsRequest as OrgQuestionDefinitionsRequest
from profiles.org.qa.handler_profile_org_update_qa                              import handler as handler_profile_org_update_qa, UpdateOrgQAForm

from profiles.org.team_members.handler_profile_org_get_team_members             import handler as handler_get_org_team_members, OrgMembersDetailForm

from profiles.common.google_maps.fetch.handler_profile_google_maps_fetch        import handler as handler_profile_google_maps_fetch, GetLocationDataGoogleMapsForm
from profiles.common.google_maps.sync.handler_profile_google_maps_sync          import handler as handler_profile_google_maps_sync, SyncGoogleMapsDataForm
from profiles.common.qr_code.handler_qr_redirect                                import handler as handler_qr_redirect, QRRedirectRequest


# Create router for app management
profile_orgs_router = APIRouter()


# -----------------------------------------
# QR Code Redirect
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 QR code scans per minute
@profile_orgs_router.get("/qro/{org_uq_id}", summary="Redirect organization QR code to profile")
@with_redirect_cache(key="profile/org/qr_redirect", invalidation_keys=["org_uq_id"], ttl=432000)  # 5 day cache
async def redirect_org_qr_code(
    org_uq_id: str,
    db: DBSession
):
    """
    Redirect organization QR code URL to the organization's profile page.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Used when scanning organization QR codes
    
    **Parameters:**
    - **org_uq_id**: Unique organization ID (e.g., 'ko-12345678')
    
    **Returns:**
    - HTTP 301 redirect to `/o/{profile_id}`
    - HTTP 404 if organization not found
    
    **Example:**
    - QR code URL: `https://kitsa.com/profile/org/qro/ko-12345678`
    - Redirects to: `https://kitsa.com/o/acme-research`
    """
    request = QRRedirectRequest(profile_type="org", unique_id=org_uq_id)
    return await handler_qr_redirect(request, db)


# -----------------------------------------
# Google Maps
# -----------------------------------------


@with_rate_limit(requests=30, window=60)  # 30 Google Maps requests per minute
@profile_orgs_router.post("/google-maps/fetch", summary="Get location data from Google Maps")
async def get_location_data_google_maps(
    form: GetLocationDataGoogleMapsForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Fetch structured location data for an organization using Google Maps data.
    
    **Parameters:**
    - **form**: Form containing Google Maps place ID and other parameters
    
    **Returns:**
    Structured location data including address components, contact info, hours, and more.
    """
    from profiles.common.google_maps.fetch.handler_profile_google_maps_fetch import ProfileType
    
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    form.type = ProfileType.ORG
    
    return await handler_profile_google_maps_fetch(form, db)


@with_rate_limit(requests=30, window=60)  # 30 sync requests per minute
@profile_orgs_router.post("/google-maps/sync", summary="Sync organization data with Google Maps information")
@with_cache_invalidation(keys=["profile/org/*"], invalidation_keys=["profile_id"])
async def sync_org_data_google_maps(
    form: SyncGoogleMapsDataForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Sync organization data in the system with information retrieved from Google Maps.
    
    **Parameters:**
    - **form**: Form containing org ID and Google Maps data to sync
    
    **Returns:**
    Confirmation of updated organization data with details of changes made.
    """
    from profiles.common.google_maps.sync.handler_profile_google_maps_sync import ProfileType
    
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    form.type = ProfileType.ORG
    
    return await handler_profile_google_maps_sync(form, db)


# -----------------------------------------
# Organization Info
# -----------------------------------------

# Get Org Basic Info
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/detail/info", summary="Get organization detail information")
@with_cache(key="profile/org/info", invalidation_keys=["profile_id"])
async def get_org_detail_info(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get detailed information about an organization including location, contact, and media.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns comprehensive organization information for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the organization to retrieve
    
    **Returns:**
    Detailed organization information including:
    - Basic organization details (name, description, logo)
    - Profile photos (original, thumbnail, medium)
    - Location information (address, coordinates)
    - Contact information (website, phone, email)
    - Media (photos, videos)
    """
    request = OrgDetailRequest(profile_id=profile_id)
    request.user_id = user_context["user_id"] if user_context else None
    request.active_org_id = user_context["active_org_id"] if user_context else None
    return await handler_get_org_info(request, db)



# Get Org Profile ID from Org ID
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{org_id}/profile_id", summary="Get organization profile ID from org ID")
async def get_org_profile_id(
    user_context: OptionalUserContext,
    org_id: int,
    db: DBSession
):
    """
    Get organization profile_id and org_uq_id from org_id.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns profile_id for URL construction
    
    **Parameters:**
    - **org_id**: Organization ID to get profile ID for
    
    **Returns:**
    Organization profile_id and org_uq_id
    """
    request = OrgProfileIdRequest(org_id=org_id)
    return await handler_get_org_profile_id(request, db)



# Get Org Simplified Detail
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/simplified", summary="Get simplified organization detail")
@with_cache(key="profile/org/simplified", invalidation_keys=["profile_id"])
async def get_org_simplified_detail(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get simplified organization information (basic details and location only).
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns simplified organization information for quick viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the organization
    
    **Returns:**
    Simplified organization information including:
    - Basic organization details
    - Location information
    - Contact information
    """
    request = OrgSimplifiedDetailRequest(profile_id=profile_id)
    request.user_id = user_context["user_id"] if user_context else None
    request.active_org_id = user_context["active_org_id"] if user_context else None
    return await handler_get_org_simplified_detail(request, db)



# Update Organization Contact Information

@with_rate_limit(requests=50, window=60)  # 50 contact updates per minute
@profile_orgs_router.put("/{profile_id}/contact", summary="Update organization contact information")
@with_cache_invalidation(keys=["profile/org/info", "profile/org/simplified"], invalidation_keys=["profile_id"])
async def update_organization_contact(
    user_context: OrgAdminContext,
    profile_id: str,
    contact_data: UpdateOrgContactForm,
    db: DBSession
):
    """
    Update contact information for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **profile_id**: Organization profile ID (path parameter)
    
    **Contact Fields (all optional, can be set to null):**
    - **website_url**: Organization website URL
    - **phone**: Contact phone number
    - **email**: Contact email address
    - **primary_contact_info**: Primary contact details (JSON object)
    - **secondary_contact_info**: Secondary contact details (JSON object)
    
    **Returns:**
    Updated contact information for the organization
    
    **Notes:**
    - Uses UPSERT operation - creates contact record if none exists, updates if it does
    - All fields can be explicitly set to null by omitting them from the request
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    contact_data.user_id = user_id
    contact_data.profile_id = profile_id
    contact_data.active_org_id = active_org_id
    return await handler_profile_org_update_contact(contact_data, db)



# Update Organization Basic Information

@with_rate_limit(requests=50, window=60)  # 50 info updates per minute
@profile_orgs_router.put("/{profile_id}/info", summary="Update organization basic information")
@with_cache_invalidation(keys=["profile/org/info", "profile/org/simplified", "profile/org/sites", "profile/org/photos", "profile/org/qa"], invalidation_keys=["profile_id"])
async def update_organization_info(
    user_context: OrgAdminContext,
    profile_id: str,
    info_data: UpdateOrgInfoForm,
    db: DBSession
):
    """
    Update basic organization information (name, description, logo, visibility).
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Fields (all optional):**
    - **name**: Organization name
    - **description**: Organization description
    - **logo_url**: Logo URL
    - **is_profile_visible**: Whether the organization profile is visible
    
    **Returns:**
    Updated organization basic information
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    info_data.user_id = user_id
    info_data.profile_id = profile_id
    info_data.active_org_id = active_org_id
    return await handler_profile_org_update_info(info_data, db)



# Update Organization Location Information

@with_rate_limit(requests=50, window=60)  # 50 location updates per minute
@profile_orgs_router.put("/{profile_id}/location", summary="Update organization location")
@with_cache_invalidation(keys=["profile/org/location", "profile/org/info", "profile/org/simplified"], invalidation_keys=["profile_id"])
async def update_organization_location(
    user_context: OrgAdminContext,
    profile_id: str,
    location_data: UpdateOrgLocationForm,
    db: DBSession
):
    """
    Update organization location and coordinates.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Location Fields (all optional):**
    - **address1**: Street address line 1
    - **address2**: Street address line 2 (optional)
    - **city**: City name
    - **state**: State/province
    - **postal_code**: ZIP/postal code
    - **country**: Country name
    - **latitude**: Latitude coordinate (decimal degrees)
    - **longitude**: Longitude coordinate (decimal degrees)
    
    **Returns:**
    Updated location information
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    location_data.user_id = user_id
    location_data.profile_id = profile_id
    location_data.active_org_id = active_org_id
    return await handler_profile_org_update_location(location_data, db)



# Update Organization Profile ID

@with_rate_limit(requests=50, window=60)  # 50 profile updates per minute
@profile_orgs_router.put("/{profile_id}/profile-id", summary="Update organization profile_id")
@with_cache_invalidation(keys=["profile/org/info"], invalidation_keys=["profile_id"])
async def update_organization_profile(
    user_context: OrgAdminContext,
    profile_id: str,
    profile_data: UpdateOrgProfileForm,
    db: DBSession
):
    """
    Update profile_id (URL slug) for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_data**: New profile_id value
    
    **Profile ID:**
    - **profile_id**: URL-friendly identifier/slug (required, must be unique)
    
    **Returns:**
    Confirmation with old and new profile_id values
    
    **Notes:**
    - profile_id must be unique across all organizations
    - Duplicate profile_id will be rejected with an error
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    profile_data.user_id = user_id
    profile_data.current_profile_id = profile_id
    profile_data.active_org_id = active_org_id
    return await handler_profile_org_update_profile_id(profile_data, db)


# -----------------------------------------
# Organization Managed Sites
# -----------------------------------------
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/sites", summary="Get organization sites list")
@with_cache(key="profile/org/sites", invalidation_keys=["profile_id"], ttl=3600)  # 1 hour cache
async def get_org_detail_sites(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: str = Query("name", description="Field to sort by"),
    sort_dir: str = Query("asc", description="Sort direction (asc or desc)"),
    # Organization-specific filters
    org_tags: List[str] = Query(None, description="Filter by organization association tags"),
    org_notes: str = Query(None, description="Search in organization notes"),
    # Location filters
    city: str = Query(None, description="Filter by city"),
    state: str = Query(None, description="Filter by state"),
    zip: str = Query(None, description="Filter by ZIP code"),
    country: str = Query(None, description="Filter by country"),
    # Trial-centric filters
    nlq: str = Query(None, description="Natural language query for filtering sites"),
    conditions: List[str] = Query(None, description="List of medical conditions to filter by"),
    sponsors: List[str] = Query(None, description="List of sponsors to filter by"),
    recruit_status: str = Query(None, description="Trial recruitment status to filter by"),
    facility_name: str = Query(None, description="Filter by facility name (partial match)"),
    nct_id: str = Query(None, description="Filter by NCT ID (partial match)")
):
    """
    Get paginated list of sites associated with an organization with comprehensive filtering.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns list of sites managed by the organization
    
    **Parameters:**
    - **profile_id**: Profile ID of the organization
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)
    - **sort_by**: Field to sort by (default: name)
    - **sort_dir**: Sort direction (asc or desc)
    
    **Organization Filters:**
    - **tags**: Filter by organization association tags
    
    **Location Filters:**
    - **city/state/zip/country**: Location-based filters
    
    **Trial-Centric Filters:**
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    
    **Returns:**
    Paginated list of sites with:
    - Site basic information (name, location)
    - Primary photo
    - Statistics (trial counts, sponsors, conditions)
    """
    # Resolve profile_id to org.id
    from common.sqlalchemy_models.user.org import Organization
    from common.models.api_models import StandardResponse, ResponseStatus
    from sqlalchemy import select
    
    org_query = select(Organization).where(Organization.profile_id == profile_id)
    org_result = await db.execute(org_query)
    org = org_result.scalars().first()
    
    if not org:
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Organization with profile_id {profile_id} not found",
            data=None
        )

    # Enforce visibility: if profile is private, only org members and Kitsa admins may view it
    if not org.is_profile_visible:
        from common.utils.util_user_permissions import check_kitsa_admin_superadmin
        is_org_member = user_context and user_context.get("active_org_id") == org.id
        if not is_org_member:
            is_kitsa_admin = (
                user_context is not None and
                await check_kitsa_admin_superadmin(user_context.get("user_id"), db)
            )
            if not is_kitsa_admin:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization with profile_id {profile_id} not found",
                    data=None
                )

    # Build filters dictionary
    filters = {"org_id": org.id, "is_public_only": True}
    if org_tags:
        filters["org_tags"] = org_tags
    if org_notes:
        filters["org_notes"] = org_notes
    if city:
        filters["city"] = city
    if state:
        filters["state"] = state
    if zip:
        filters["zip"] = zip
    if country:
        filters["country"] = country
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id

    # Use common site list handler with org_id filter
    request = SiteListForm(
        user_id=None,
        filters=filters,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        },
        include_org_association=True  # Include org tags, notes and is_public for managed sites
    )
    return await handler_site_list(request, db)


# -----------------------------------------
# Managed Sites (Active Organization Context)
# -----------------------------------------
@with_rate_limit(requests=100, window=60)  # 100 requests per minute for authenticated management
@profile_orgs_router.get("/sites", summary="Get Sites managed by the active organization")
async def get_managed_sites(
    user_context        : OrgViewerContext,
    db                  : DBSession,
    page                : int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit               : int = Query(20, ge=1, le=100, description="Number of items per page"),
    
    # Organization site specific filters
    search              : str = Query(None, description="Search in site name, address, or organization notes"),
    org_tags            : List[str] = Query(None, description="Filter by organization tags (finds records containing any of these tags)"),
    org_notes           : str = Query(None, description="Search in organization notes"),
    
    # Location filters
    city                : str = Query(None, description="Filter by city"),
    state               : str = Query(None, description="Filter by state"),
    zip                 : str = Query(None, description="Filter by ZIP code"),
    country             : str = Query(None, description="Filter by country"),
    
    # Trial-centric filters (same as saved sites)
    nlq                 : str = Query(None, description="Natural language query for filtering sites"),
    conditions          : List[str] = Query(None, description="List of medical conditions to filter by"),
    sponsors            : List[str] = Query(None, description="List of sponsors to filter by"),
    recruit_status      : str = Query(None, description="Trial recruitment status to filter by"),
    facility_name       : str = Query(None, description="Filter by facility name (partial match)"),
    nct_id              : str = Query(None, description="Filter by NCT ID (partial match)"),
):
    """
    Get a paginated list of sites managed by the active organization with comprehensive filtering options.
    
    **Authentication Required:**
    - Uses the active organization from the user's context
    - Route: /profile/org/sites (without profile_id)
    
    **Pagination:**
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)
    
    **Organization Filters:**
    - **search**: Search in site name, address, or organization notes
    - **tags**: List of organization tags to filter by (finds records containing any of these tags)
    
    **Location Filters:**
    - **city/state/zip/country**: Location-based filters
    
    **Trial-Centric Filters:**
    - **nlq**: Natural language query (e.g., "breast cancer trials from Pfizer")
    - **conditions**: List of specific medical conditions
    - **sponsors**: List of trial sponsors
    - **recruit_status**: Recruitment status of the trial
    - **facility_name**: Filter by facility name (partial match)
    - **nct_id**: Filter by NCT ID (partial match)
    """
    # Extract user context data
    user_id = user_context["user_id"]
    # Override active_org_id from user_context (for caching to work properly)
    active_org_id = user_context["active_org_id"]
    
    # Build filters dictionary
    filters = {"org_id": active_org_id}
    if search:
        filters["search"] = search
    if org_tags:
        filters["org_tags"] = org_tags
    if org_notes:
        filters["org_notes"] = org_notes
    if city:
        filters["city"] = city
    if state:
        filters["state"] = state
    if zip:
        filters["zip"] = zip
    if country:
        filters["country"] = country
    if nlq:
        filters["nlq"] = nlq
    if conditions:
        filters["conditions"] = conditions
    if sponsors:
        filters["sponsors"] = sponsors
    if recruit_status:
        filters["recruit_status"] = recruit_status
    if facility_name:
        filters["facility_name"] = facility_name
    if nct_id:
        filters["nct_id"] = nct_id
    
    # Use common site list handler with org_id filter
    request = SiteListForm(
        user_id=user_id,
        filters=filters,
        pagination={
            "page": page,
            "limit": limit
        },
        include_org_association=True  # Include org tags, notes and is_public
    )
    
    result = await handler_site_list(request, db)
    
    # Cache the result - just use locals() to capture all parameters!
    await add_cache_for_entities(
        key="profile/org/managed_sites",
        invalidation_keys=["active_org_id"],
        data=result,
        ttl=1800,  # 30 minutes
        **locals()  # Automatically captures all function parameters
    )
    
    return result


# -----------------------------------------
# Toggle Site Association is_public (Org Manage Side)
# -----------------------------------------
@with_rate_limit(requests=100, window=60)
@profile_orgs_router.patch("/sites/association_is_public", summary="Toggle is_public for an org-site association")
async def toggle_org_site_association_is_public(
    user_context: OrgAdminContext,
    db: DBSession,
    form_data: ToggleOrgSiteIsPublicForm
):
    """
    Toggle the is_public flag on an org-site association.

    **Authentication Required:**
    - Requires org admin role
    - org_id is taken from the request body and must match an association the org owns

    **Body:**
    - **org_id**: Organization ID (must match active org)
    - **site_id**: Site ID of the association to update
    - **is_public**: Boolean — whether the association should appear on the public org profile
    """
    from common.sqlalchemy_models.user.org import Organization
    from common.sqlalchemy_models.sites.site import KitsaSite

    result = await handler_toggle_org_site_is_public(form_data, db)

    try:
        org_profile_id_row = await db.execute(
            select(Organization.profile_id).where(Organization.id == form_data.org_id)
        )
        org_profile_id = org_profile_id_row.scalar_one_or_none()

        # Resolve site profile_id for managing_orgs cache invalidation
        site_profile_id = form_data.profile_id
        if site_profile_id is None and form_data.site_id is not None:
            site_pid_row = await db.execute(
                select(KitsaSite.profile_id).where(KitsaSite.id == form_data.site_id)
            )
            site_profile_id = site_pid_row.scalar_one_or_none()

        redis = await get_redis_client()

        if site_profile_id:
            await invalidate_cache_for_entities(
                keys=["profile/site/managing_orgs"],
                invalidation_params={"profile_id": site_profile_id},
                redis=redis
            )
        if org_profile_id:
            await invalidate_cache_for_entities(
                keys=["profile/org/sites"],
                invalidation_params={"profile_id": org_profile_id},
                redis=redis
            )
            await invalidate_cache_for_entities(
                keys=["profile/org/managed_sites"],
                invalidation_params={"active_org_id": form_data.org_id},
                redis=redis
            )
            # Also invalidate the internal site_list/table cache for this org.
            # New entries use an "org_id=N" prefix; legacy entries only have a
            # hash.  Scan and delete both forms with a broad prefix match so no
            # stale data lingers regardless of when the entry was written.
            try:
                keys_to_delete = []
                async for cache_key in redis.scan_iter(match="site_list/table:*"):
                    keys_to_delete.append(cache_key)
                for cache_key in keys_to_delete:
                    await redis.delete(cache_key)
                if keys_to_delete:
                    logger.info(f"Invalidated {len(keys_to_delete)} site_list/table cache keys for org_id={form_data.org_id}")
            except Exception as scan_err:
                logger.warning(f"site_list/table broad invalidation failed: {scan_err}")
    except Exception as e:
        logger.error(f"Cache invalidation failed for toggle_org_site_is_public: {e}")

    return result


# -----------------------------------------
# Organization Photos
# -----------------------------------------

# Get Organization Photos
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_orgs_router.get("/{profile_id}/photos", summary="List organization photos")
@with_cache(key="profile/org/photos", invalidation_keys=["profile_id"])
async def list_organization_photos(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    List all photos for an organization by profile_id.
    
    **Parameters:**
    - **profile_id**: Organization profile_id (URL slug)
    
    **Returns:**
    List of all organization photos with URLs and metadata
    """
    list_request = OrgPhotosListRequest(
        profile_id=profile_id,
        user_id=user_context.get("user_id") if user_context else None,
        active_org_id=user_context.get("active_org_id") if user_context else None
    )
    return await handler_get_org_photos(list_request, db)

# Delete Organization Photo

@with_rate_limit(requests=50, window=60)  # 50 photo deletions per minute
@profile_orgs_router.delete("/{profile_id}/photos/{photo_id}", summary="Delete organization photo")
@with_cache_invalidation(keys=["profile/org/photos", "profile/org/info"], invalidation_keys=["profile_id"])
async def delete_organization_photo(
    user_context: OrgAdminContext,
    profile_id: str,
    photo_id: int,
    db: DBSession
):
    """
    Delete a specific organization photo.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **photo_id**: ID of the photo to delete
    
    **Returns:**
    Confirmation of deletion
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    delete_request = OrgPhotoDeleteRequest(
        profile_id=profile_id,
        photo_id=photo_id,
        user_id=user_id,
        active_org_id=active_org_id
    )
    return await handler_delete_org_photo(delete_request, db)


# Delete All Organization Photos

@with_rate_limit(requests=50, window=60)  # 50 bulk deletions per minute
@profile_orgs_router.delete("/{profile_id}/photos", summary="Delete all organization photos")
@with_cache_invalidation(keys=["profile/org/photos", "profile/org/info"], invalidation_keys=["profile_id"])
async def delete_all_organization_photos(
    user_context: OrgAdminContext,
    profile_id: str,
    db: DBSession
):
    """
    Delete all organization photos.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Warning:**
    This will delete ALL photos for the organization. This action cannot be undone.
    
    **Returns:**
    Confirmation of deletion with count of deleted photos
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    delete_all_request = OrgPhotosDeleteAllRequest(
        profile_id=profile_id,
        user_id=user_id,
        active_org_id=active_org_id
    )
    return await delete_all_org_photos_handler(delete_all_request, db)


# Upload Organization Photos

@with_rate_limit(requests=50, window=60)  # 50 photo uploads per minute
@profile_orgs_router.post("/{profile_id}/photos", summary="Upload organization photos")
@with_cache_invalidation(keys=["profile/org/photos", "profile/org/info"], invalidation_keys=["profile_id"])
async def upload_organization_photos(
    user_context: OrgAdminContext,
    profile_id: str,
    request: Request,
    db: DBSession
):
    """
    Upload multiple photos for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Request:**
    - Multipart form data with photo files
    - Supports multiple photos in a single request
    
    **Returns:**
    List of uploaded photos with their URLs and metadata
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    # Parse the multipart form data
    photo_data = await parse_org_photo_upload_form(request)
    photo_data.user_id = user_id
    photo_data.profile_id = profile_id
    photo_data.active_org_id = active_org_id
    
    return await handler_upload_org_photo(photo_data, db)

# -----------------------------------------
# Organization Profile Photo
# -----------------------------------------

# Get Organization Profile Photo
@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_orgs_router.get("/{profile_id}/profile-photo", summary="List organization profile photos")
@with_cache(key="profile/org/profile_photo", invalidation_keys=["profile_id"])
async def list_organization_profile_photos(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    List profile photo information for an organization by profile_id.
    
    **Parameters:**
    - **profile_id**: Organization profile_id (URL slug)
    
    **Returns:**
    Profile photo information including URLs and presence flag
    """
    list_request = OrgProfilePhotosListRequest(profile_id=profile_id)
    return await handler_get_org_profile_photo(list_request, db)


# Delete Organization Profile Photo
@with_rate_limit(requests=50, window=60)  # 50 profile photo deletions per minute
@profile_orgs_router.delete("/{profile_id}/profile-photo", summary="Delete organization profile photo")
@with_cache_invalidation(keys=["profile/org/profile_photo", "profile/org/info", "profile/org/simplified"], invalidation_keys=["profile_id"])
async def delete_organization_profile_photo(
    user_context: OrgAdminContext,
    profile_id: str,
    db: DBSession
):
    """
    Delete the profile photo for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Returns:**
    Confirmation of deletion
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    delete_request = OrgProfilePhotosDeleteRequest(
        profile_id=profile_id,
        user_id=user_id,
        active_org_id=active_org_id
    )
    return await handler_delete_org_profile_photo(delete_request, db)

# Update Organization Profile Photo

@with_rate_limit(requests=50, window=60)  # 50 profile photo updates per minute
@profile_orgs_router.put("/{profile_id}/profile-photo", summary="Update organization profile photo")
@with_cache_invalidation(keys=["profile/org/profile_photo", "profile/org/info", "profile/org/simplified"], invalidation_keys=["profile_id"])
async def update_organization_profile_photo(
    user_context: OrgAdminContext,
    profile_id: str,
    request: Request,
    db: DBSession
):
    """
    Update the profile photo for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    - **profile_photo**: New profile photo file (image)
    
    **Returns:**
    Confirmation with the new profile photo URL and metadata
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    # Parse the multipart form data
    profile_photo_data = await parse_org_profile_photo_upload_form(request)
    profile_photo_data.user_id = user_id
    profile_photo_data.profile_id = profile_id
    profile_photo_data.active_org_id = active_org_id
    
    return await handler_update_org_profile_photo_upload(profile_photo_data, db)


# -----------------------------------------
# Organization Questions & Answers
# -----------------------------------------

# Get Organization Q&A Answers Data
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/detail/qa", summary="Get organization Q&A data")
@with_cache(key="profile/org/qa", invalidation_keys=["profile_id"])
async def get_org_detail_qa(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get organization Q&A information organized by groups.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns organization Q&A data for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the organization
    
    **Returns:**
    Q&A data organized by groups with question names and values
    """
    request = OrgDataDisplayRequest(
        profile_id=profile_id,
        user_id=user_context.get("user_id") if user_context else None,
        active_org_id=user_context.get("active_org_id") if user_context else None
    )
    return await handler_get_org_qa(request, db)

# Get Organization Q&A Question Definitions
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/qa/def", summary="Get question definitions for organization Q&A form")
@with_cache(key="profile/org/qa_def", invalidation_keys=["profile_id"])
async def get_org_qa_definitions(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession,
    include_inactive: bool = Query(False, description="Include inactive questions")
):
    """
    Get all question definitions for populating the organization Q&A edit form.
    
    **Parameters:**
    - **profile_id**: Organization profile_id (URL slug)
    
    **Returns:**
    Question definitions organized by groups with their configuration:
    - Question labels and IDs
    - Form field types (text, textarea, multiselect, etc.)
    - Data types (string, integer, array, etc.)
    - Allowed values/options for select fields
    - Required field indicators
    
    **Use Case:**
    Use this endpoint to dynamically generate the organization Q&A form on the frontend.
    """
    request = OrgQuestionDefinitionsRequest(include_inactive=include_inactive)
    return await handler_profile_org_get_qa_definitions(request, db)


# Update Organization Q&A Answers

@with_rate_limit(requests=50, window=60)  # 50 QA updates per minute
@profile_orgs_router.put("/{profile_id}/qa", summary="Update organization Q&A information")
@with_cache_invalidation(keys=["profile/org/qa", "profile/org/qa_def"], invalidation_keys=["profile_id"])
async def update_organization_qa(
    user_context: OrgAdminContext,
    profile_id: str,
    qa_data: UpdateOrgQAForm,
    db: DBSession
):
    """
    Update Q&A information for the organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization
    
    **Parameters:**
    - **org_id**: Organization ID (path parameter)
    
    **Request Format:**
    ```json
    {
        "answers": {
            "year_established": 1995,
            "org_overview": "Leading research organization",
            "total_team": 47,
            "languages_spoken": {
                "standard": ["english", "spanish"],
                "custom": ["American Sign Language"]
            },
            "therapeutic_areas_primary": ["oncology", "cardiology"],
            "total_clients": 234
        }
    }
    ```
    
    **Data Types Supported:**
    - **string/text**: Plain text values
    - **integer/float**: Numeric values
    - **boolean**: true/false values
    - **array**: List of values (for multiselect)
    - **multiselect_with_other**: Object with "standard" and "custom" arrays
    
    **Validation:**
    - Values are validated against question definitions
    - Standard values must match allowed options
    - Data types are strictly enforced
    - Invalid values are rejected with warnings
    
    **Returns:**
    Confirmation of updated questions with validation warnings if any
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    qa_data.user_id = user_id
    qa_data.profile_id = profile_id
    qa_data.active_org_id = active_org_id
    return await handler_profile_org_update_qa(qa_data, db)


# -----------------------------------------
# Organization Team Members
# -----------------------------------------

# Get Organization Team Members
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_orgs_router.get("/{profile_id}/detail/team_members", summary="Get organization team members")
@with_cache(key="profile/org/team_members", invalidation_keys=["profile_id"])
async def get_org_detail_team_members(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get list of team members associated with an organization.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns team member information for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the organization
    
    **Returns:**
    List of team members with their details (name, title, contact info, etc.)
    """
    request = OrgMembersDetailForm(profile_id=profile_id)
    return await handler_get_org_team_members(request, db)






