from fastapi import APIRouter, Query, Request, Depends
from typing import List, Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext, OrgAdminContext, OrgViewerContext, OptionalUserContext
from common.cache.route_cache   import with_cache, with_cache_invalidation, with_redirect_cache
from common.security            import with_rate_limit


# -----------------------
# PROFILE - SITES
# -----------------------

from profiles.sites.info.handler_profile_site_get_info                                import handler as handler_get_site_info, SiteDetailRequest
from profiles.sites.info.handler_profile_site_get_simplified_detail                   import handler as handler_get_site_simplified_detail, SiteSimplifiedDetailRequest
from profiles.sites.info.handler_profile_site_get_profile_id                          import handler as handler_get_site_profile_id, SiteProfileIdRequest
from profiles.sites.info.handler_profile_sites_update_contact                         import handler as handler_profile_sites_update_contact, UpdateSiteContactForm
from profiles.sites.info.handler_profile_sites_update_profile_id                      import handler as handler_profile_sites_update_profile_id, UpdateSiteProfileForm

from profiles.sites.photos.handler_profile_site_get_photos                              import handler as handler_list_site_photos, SitePhotosListRequest
from profiles.sites.photos.handler_profile_site_photo_delete                          import handler as handler_delete_site_photo, delete_all_site_photos_handler, SitePhotoDeleteRequest, SitePhotosDeleteAllRequest
from profiles.sites.photos.handler_profile_site_photo_upload                          import handler as handler_upload_site_photo, parse_site_photo_upload_form, SitePhotoUploadForm
from profiles.sites.photos.handler_profile_site_photo_set_primary                     import handler as handler_set_site_photo_primary, SitePhotoSetPrimaryRequest
from profiles.sites.photos.handler_profile_site_reorder_photos                        import handler as handler_reorder_site_photos, SiteReorderPhotosRequest

from profiles.sites.qa.handler_profile_site_get_qa                                  import handler as handler_get_site_qa, SiteDataDisplayRequest
from profiles.sites.qa.handler_profile_sites_get_qa_def                               import handler as handler_get_qa_definitions, QuestionDefinitionsRequest
from profiles.sites.qa.handler_profile_sites_update_qa                                import handler as handler_profile_sites_update_qa, UpdateSiteQAForm

from profiles.sites.trials.handler_manage_sites_update_trials_add                     import handler as handler_trial_addition, AddSiteTrialForm
from profiles.sites.trials.handler_manage_sites_update_trials_delete                  import handler as handler_trial_deletion, DeleteSiteTrialForm
from profiles.sites.trials.handler_profile_site_get_trials                            import handler as handler_get_site_trials, SiteDetailTrialsRequest

from profiles.sites.team_members.handler_profile_site_get_team_members                     import handler as handler_get_site_team_members, SiteMembersDetailForm
from profiles.sites.team_members.handler_profile_sites_create_team_member             import handler as handler_create_site_team_member, CreateSiteMemberForm
from profiles.sites.team_members.handler_profile_sites_update_team_member             import handler as handler_profile_sites_update_team_member, UpdateSiteMemberForm
from profiles.sites.team_members.handler_profile_sites_delete_team_member             import handler as handler_delete_site_team_member, DeleteSiteMemberForm

from profiles.common.google_maps.fetch.handler_profile_google_maps_fetch        import handler as handler_profile_google_maps_fetch, GetLocationDataGoogleMapsForm
from profiles.common.google_maps.sync.handler_profile_google_maps_sync          import handler as handler_profile_google_maps_sync, SyncGoogleMapsDataForm
from profiles.common.qr_code.handler_qr_redirect                                import handler as handler_qr_redirect, QRRedirectRequest

from curation.update.handler_curation_toggle_org_site_is_public                 import handler as handler_toggle_org_site_is_public, ToggleOrgSiteIsPublicForm
from profiles.sites.orgs.handler_profile_site_get_managing_orgs                 import handler as handler_get_site_managing_orgs, SiteManagingOrgsRequest


# Create router for site management
profile_sites_router = APIRouter()


# -----------------------------------------
# QR Code Redirect
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 QR code scans per minute
@profile_sites_router.get("/qrs/{kitsa_id}", summary="Redirect site QR code to profile")
@with_redirect_cache(key="profile/site/qr_redirect", invalidation_keys=["kitsa_id"], ttl=432000)  # 5 day cache
async def redirect_site_qr_code(
    kitsa_id: str,
    db: DBSession
):
    """
    Redirect site QR code URL to the site's profile page.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Used when scanning site QR codes
    
    **Parameters:**
    - **kitsa_id**: Unique site ID (e.g., 'ks-87654321')
    
    **Returns:**
    - HTTP 301 redirect to `/s/{profile_id}`
    - HTTP 404 if site not found
    
    **Example:**
    - QR code URL: `https://kitsa.com/profile/sites/qrs/ks-87654321`
    - Redirects to: `https://kitsa.com/s/johns-hopkins-baltimore`
    """
    request = QRRedirectRequest(profile_type="site", unique_id=kitsa_id)
    return await handler_qr_redirect(request, db)


# -----------------------------------------
# Google Maps
# -----------------------------------------


@with_rate_limit(requests=30, window=60)  # 30 Google Maps requests per minute
@profile_sites_router.post("/google-maps/fetch", summary="Get location data from Google Maps")
async def get_location_data_google_maps(
    form: GetLocationDataGoogleMapsForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Fetch structured location data for a site using Google Maps data.
    
    **Parameters:**
    - **form**: Form containing Google Maps place ID and other parameters
    
    **Returns:**
    Structured location data including address components, contact info, hours, and more.
    """
    from profiles.common.google_maps.fetch.handler_profile_google_maps_fetch import ProfileType
    
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    form.type = ProfileType.SITE
    
    return await handler_profile_google_maps_fetch(form, db)


@with_rate_limit(requests=30, window=60)  # 30 sync requests per minute
@profile_sites_router.post("/google-maps/sync", summary="Sync site data with Google Maps information")
@with_cache_invalidation(keys=["profile/site/*"], invalidation_keys=["profile_id"])
async def sync_site_data_google_maps(
    form: SyncGoogleMapsDataForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Sync site data in the system with information retrieved from Google Maps.
    
    **Parameters:**
    - **form**: Form containing site ID and Google Maps data to sync
    
    **Returns:**
    Confirmation of updated site data with details of changes made.
    """
    from profiles.common.google_maps.sync.handler_profile_google_maps_sync import ProfileType
    
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    form.type = ProfileType.SITE
    
    return await handler_profile_google_maps_sync(form, db)


# -----------------------------------------
# Site Detail Viewing (Public)
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/detail/info", summary="Get site detail information")
@with_cache(key="profile/site/info", invalidation_keys=["profile_id"])
async def get_site_detail_info(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get detailed information about a site including locations, media, conditions, and sponsors.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns comprehensive site information for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the site to retrieve
    
    **Returns:**
    Detailed site information including:
    - Basic site details (name, status, profile completion)
    - Contact information (website, phone, email)
    - Locations (name, address, coordinates)
    - Media (photos, videos)
    - Associated conditions and sponsors
    - Statistics (trial counts, patient metrics)
    """
    request = SiteDetailRequest(profile_id=profile_id)
    return await handler_get_site_info(request, db)


@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/simplified", summary="Get simplified site detail")
@with_cache(key="profile/site/simplified", invalidation_keys=["profile_id"])
async def get_site_simplified_detail(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get simplified site information (basic details and locations only).
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns simplified site information for quick viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the site
    
    **Returns:**
    Simplified site information including:
    - Basic site details
    - Contact information
    - Locations
    """
    request = SiteSimplifiedDetailRequest(profile_id=profile_id)
    return await handler_get_site_simplified_detail(request, db)


@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{site_id}/profile_id", summary="Get site profile ID from site ID")
async def get_site_profile_id(
    user_context: OptionalUserContext,
    site_id: int,
    db: DBSession
):
    """
    Get site profile_id and kitsa_id from site_id.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns profile_id for URL construction
    
    **Parameters:**
    - **site_id**: Site ID to get profile ID for
    
    **Returns:**
    Site profile_id and kitsa_id
    """
    request = SiteProfileIdRequest(site_id=site_id)
    return await handler_get_site_profile_id(request, db)


# -----------------------------------------
# Site Info Management
# -----------------------------------------

@with_rate_limit(requests=50, window=60)  # 50 profile updates per minute
@profile_sites_router.put("/{profile_id}/profile-id", summary="Update site profile_id")
@with_cache_invalidation(keys=["profile/site/*"], invalidation_keys=["profile_id"])
async def update_site_profile(
    user_context: OrgAdminContext,
    profile_id: str,
    profile_data: UpdateSiteProfileForm,
    db: DBSession
):
    """
    Update profile_id (URL slug) for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    - OR must be a Kitsa admin/superadmin
    
    **Parameters:**
    - **current_profile_id**: Current profile ID of the site to update
    - **profile_data**: New profile_id value
    
    **Profile ID:**
    - **profile_id**: URL-friendly identifier/slug (required, must be unique)
    
    **Returns:**
    Confirmation with old and new profile_id values
    
    **Notes:**
    - profile_id must be unique across all sites
    - Duplicate profile_id will be rejected with an error
    - Organization must have access to the site to update profile_id
    """
    # Extract user context data
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    # Set system fields
    profile_data.user_id = user_id
    profile_data.current_profile_id = profile_id
    profile_data.active_org_id = active_org_id
    
    return await handler_profile_sites_update_profile_id(profile_data, db)


@with_rate_limit(requests=50, window=60)  # 50 contact updates per minute
@profile_sites_router.put("/{profile_id}/contact", summary="Update site contact information")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/simplified"], invalidation_keys=["profile_id"])
async def update_site_contact(
    user_context: OrgAdminContext,
    profile_id: str,
    contact_data: UpdateSiteContactForm,
    db: DBSession
):
    """
    Update contact information for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Profile ID of the site to update contact information for
    - **contact_data**: Contact information to update
    
    **Contact Fields (all optional, can be set to null):**
    - **website_url**: Site website URL
    - **phone**: Contact phone number
    - **email**: Contact email address
    - **primary_contact_info**: Primary contact details (JSON object)
    - **secondary_contact_info**: Secondary contact details (JSON object)
    
    **Returns:**
    Updated contact information for the site
    
    **Notes:**
    - Uses UPSERT operation - creates contact record if none exists, updates if it does
    - All fields can be explicitly set to null by omitting them from the request
    - Organization must have access to the site to update contact information
    """
    # Extract user context data
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    # Set system fields
    contact_data.user_id = user_id
    contact_data.profile_id = profile_id
    contact_data.active_org_id = active_org_id
    
    return await handler_profile_sites_update_contact(contact_data, db)


# -----------------------------------------
# Site Photos
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/photos", summary="List site photos")
@with_cache(key="profile/site/photos", invalidation_keys=["profile_id"])
async def list_site_photos(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    List all photos for a site by profile_id.
    
    **Parameters:**
    - **profile_id**: Site profile_id (URL slug)
    
    **Returns:**
    List of all site photos with URLs and metadata, ordered by primary status first
    """
    list_request = SitePhotosListRequest(profile_id=profile_id)
    return await handler_list_site_photos(list_request, db)


@with_rate_limit(requests=50, window=60)  # 50 photo uploads per minute
@profile_sites_router.post("/{profile_id}/photos", summary="Upload site photos")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/photos"], invalidation_keys=["profile_id"])
async def upload_site_photos(
    user_context: OrgAdminContext,
    profile_id: str,
    request: Request,
    db: DBSession
):
    """
    Upload photos for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Profile ID of the site (path parameter)
    - **photos**: Dictionary of photo_id (1-10) to photo files and metadata
    
    **Features:**
    - Upload up to 10 photos per request (respecting total site limit)
    - Only one photo can be marked as primary per request
    - If no photo is marked primary and site has no existing primary, photo_id 1 becomes primary
    - Each photo supports title, description, and primary flag
    - Replaces existing photos with same photo_id
    - Atomic operation - all photos upload or none do
    
    **Returns:**
    Uploaded photo details with URLs
    """
    # Parse the multipart form data
    photo_data = await parse_site_photo_upload_form(request)
    return await handler_upload_site_photo(photo_data, db)


@with_rate_limit(requests=50, window=60)
@profile_sites_router.put("/{profile_id}/photos/reorder", summary="Reorder site photos")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/photos"], invalidation_keys=["profile_id"])
async def reorder_site_photos(
    user_context: OrgAdminContext,
    profile_id: str,
    db: DBSession,
    form: SiteReorderPhotosRequest,
):
    """
    Reorder site photos and optionally set a new primary photo.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Site profile_id (URL slug)
    - **photo_ids**: List of existing photo IDs in the new desired order (must include all existing photos)
    - **primary_photo_id**: Optional photo ID to set as primary (must be in photo_ids list)
    
    **Returns:**
    Updated list of site photos with new order and primary status
    """
    form.profile_id = profile_id
    
    return await handler_reorder_site_photos(form, db)


@with_rate_limit(requests=50, window=60)  # 50 photo deletions per minute
@profile_sites_router.delete("/{profile_id}/photos/{photo_id}", summary="Delete site photo")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/photos"], invalidation_keys=["profile_id"])
async def delete_site_photo(
    user_context: OrgAdminContext,
    profile_id: str,
    photo_id: int,
    db: DBSession
):
    """
    Delete a specific site photo.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Site profile_id (URL slug)
    - **photo_id**: ID of the photo to delete
    
    **Returns:**
    Confirmation of deletion
    """
    delete_request = SitePhotoDeleteRequest(
        profile_id=profile_id,
        photo_id=photo_id
    )
    return await handler_delete_site_photo(delete_request, db)


@with_rate_limit(requests=50, window=60)  # 50 primary updates per minute
@profile_sites_router.put("/{profile_id}/photos/{photo_id}/primary", summary="Set site photo as primary")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/photos"], invalidation_keys=["profile_id"])
async def set_site_photo_primary(
    user_context: OrgAdminContext,
    profile_id: str,
    photo_id: int,
    db: DBSession
):
    """
    Set a specific site photo as the primary photo.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Site profile_id (URL slug)
    - **photo_id**: ID of the photo to set as primary (1-10)
    
    **Returns:**
    Confirmation with photo details including URLs
    """
    set_primary_request = SitePhotoSetPrimaryRequest(
        profile_id=profile_id,
        photo_id=photo_id
    )
    return await handler_set_site_photo_primary(set_primary_request, db)


@with_rate_limit(requests=50, window=60)  # 50 bulk deletions per minute
@profile_sites_router.delete("/{profile_id}/photos", summary="Delete all site photos")
@with_cache_invalidation(keys=["profile/site/info", "profile/site/photos"], invalidation_keys=["profile_id"])
async def delete_all_site_photos(
    user_context: OrgAdminContext,
    profile_id: str,
    db: DBSession
):
    """
    Delete all site photos.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Site profile_id (URL slug)
    
    **Warning:**
    This will delete ALL photos for the site. This action cannot be undone.
    
    **Returns:**
    Confirmation of deletion with count of deleted photos
    """
    delete_all_request = SitePhotosDeleteAllRequest(profile_id=profile_id)
    return await delete_all_site_photos_handler(delete_all_request, db)


# -----------------------------------------
# Site Q&A
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/detail/qa", summary="Get site Q&A data")
@with_cache(key="profile/site/qa", invalidation_keys=["profile_id"])
async def get_site_detail_qa(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get site Q&A information organized by groups.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns site Q&A data for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the site
    
    **Returns:**
    Q&A data organized by groups with question names and values
    """
    request = SiteDataDisplayRequest(profile_id=profile_id)
    return await handler_get_site_qa(request, db)


@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/qa/def", summary="Get question definitions for site Q&A form")
@with_cache(key="profile/site/qa_def", invalidation_keys=["profile_id"])
async def get_qa_definitions(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession,
    include_inactive: bool = Query(False, description="Include inactive questions")
):
    """
    Get all question definitions for populating the site Q&A edit form.
    
    **Returns:**
    Question definitions organized by groups with their configuration:
    - Question labels and IDs
    - Form field types (text, textarea, multiselect, etc.)
    - Data types (string, integer, array, etc.)
    - Allowed values/options for select fields
    - Required field indicators
    
    **Use Case:**
    Use this endpoint to dynamically generate the site Q&A form on the frontend.
    """
    request = QuestionDefinitionsRequest(include_inactive=include_inactive)
    return await handler_get_qa_definitions(request, db)


@with_rate_limit(requests=50, window=60)  # 50 QA updates per minute
@profile_sites_router.put("/{profile_id}/qa", summary="Update site Q&A information")
@with_cache_invalidation(keys=["profile/site/qa", "profile/site/qa_def", "profile/site/info"], invalidation_keys=["profile_id"])
async def update_site_qa(
    user_context: OrgAdminContext,
    profile_id: str,
    qa_data: UpdateSiteQAForm,
    db: DBSession
):
    """
    Update Q&A information for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    - OR must be a Kitsa admin/superadmin
    
    **Parameters:**
    - **profile_id**: Profile ID of the site to update Q&A for
    - **qa_data**: Dictionary of question_name: answer_value pairs
    
    **Request Format:**
    ```json
    {
        "answers": {
            "year_established": 1995,
            "site_overview": "Leading research center",
            "total_team": 47,
            "languages_spoken": {
                "standard": ["english", "spanish"],
                "custom": ["American Sign Language"]
            },
            "therapeutic_areas_primary": ["oncology", "cardiology"],
            "phase_1_unit": true,
            "total_beds": 234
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
    # Extract user context data
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    # Set system fields
    qa_data.user_id = user_id
    qa_data.profile_id = profile_id
    qa_data.active_org_id = active_org_id
    
    return await handler_profile_sites_update_qa(qa_data, db)


# -----------------------------------------
# Site Team Members
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@profile_sites_router.get("/{profile_id}/detail/team_members", summary="Get site team members")
@with_cache(key="profile/site/team_members", invalidation_keys=["profile_id"])
async def get_site_detail_team_members(
    user_context: CurrentUserContext,
    profile_id: str,
    db: DBSession
):
    """
    Get list of team members associated with a site.
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Returns team member information for viewing
    
    **Parameters:**
    - **profile_id**: Profile ID of the site
    
    **Returns:**
    List of team members with their details (name, title, contact info, etc.)
    """
    request = SiteMembersDetailForm(
        profile_id=profile_id,
        user_id=user_context['user_id'],
        active_org_type=user_context['org_type']
    )
    return await handler_get_site_team_members(request, db)


@with_rate_limit(requests=50, window=60)  # 50 member creations per minute
@profile_sites_router.post("/{profile_id}/team-members", summary="Create a new site team member")
@with_cache_invalidation(keys=["profile/site/team_members"], invalidation_keys=["profile_id"])
async def create_site_team_member(
    user_context: OrgAdminContext,
    profile_id: str,
    form: CreateSiteMemberForm,
    db: DBSession
):
    """
    Create a new team member for a site managed by the active organization.
        
    **Required Fields:**
    - **profile_id**: Profile ID of the site
    - **first_name**: Team member's first name
    - **last_name**: Team member's last name
    - **role**: Team member's role (e.g., "Principal Investigator", "Clinical Coordinator")
    
    **Optional Fields:**
    - **middle_name**: Middle name
    - **title**: Professional title (Dr., Prof., etc.)
    - **email**: Email address
    - **phone**: Office phone number
    - **mobile_phone**: Mobile phone number
    - **department**: Department name
    - **job_title**: Specific job title
    - **is_active**: Active status (default: true)
    - **credentials**: List of credentials (e.g., ["MD", "PhD"])
    - **qualifications**: JSON object with additional qualifications
    - **social_profiles**: JSON object with social media profiles
    - **cv_url**: URL to CV document
    - **cv_filename**: Original CV filename
    - **cv_info**: List of CV details
    - **tags**: List of tags for skills/expertise
    - **notes**: Internal notes
    - **external_references**: JSON object with external profile links
    
    **Request Example:**
    ```json
    {
        "first_name": "John",
        "last_name": "Smith",
        "middle_name": "Michael",
        "title": "Dr.",
        "email": "john.smith@example.com",
        "role": "Principal Investigator",
        "credentials": ["MD", "PhD"],
        "tags": ["oncology", "clinical trials"]
    }
    ```
    
    **Returns:**
    Created team member with full details including generated ID and display_name
    """
    form.profile_id = profile_id
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']

    return await handler_create_site_team_member(form, db)


@with_rate_limit(requests=50, window=60)  # 50 member updates per minute
@profile_sites_router.put("/{profile_id}/team-members/{member_id}", summary="Update an existing site team member")
@with_cache_invalidation(keys=["profile/site/team_members"], invalidation_keys=["profile_id"])
async def update_site_team_member(
    user_context: OrgAdminContext,
    profile_id: str,
    member_id: int,
    update_data: UpdateSiteMemberForm,
    db: DBSession
):
    """
    Update information for an existing site team member.

    **Parameters:**
    - **profile_id**: Profile ID of the site (for validation and cache invalidation)
    - **member_id**: ID of the team member to update

    **Partial Updates Supported:**
    All fields are optional - only provided fields will be updated.
    This allows for partial updates without needing to send the entire member object.

    **Updatable Fields:**
    - **first_name**: First name
    - **last_name**: Last name
    - **middle_name**: Middle name
    - **title**: Professional title
    - **email**: Email address
    - **phone**: Office phone number
    - **mobile_phone**: Mobile phone number
    - **department**: Department name
    - **role**: Role
    - **job_title**: Job title
    - **is_active**: Active status
    - **credentials**: List of credentials
    - **qualifications**: JSON object with qualifications
    - **social_profiles**: JSON object with social profiles
    - **cv_url**: URL to CV document
    - **cv_filename**: CV filename
    - **cv_info**: List of CV details
    - **tags**: List of tags
    - **notes**: Internal notes
    - **external_references**: JSON object with external references

    **Request Example (partial update):**
    ```json
    {
        "email": "john.smith.new@example.com",
        "phone": "+1-555-9999",
        "department": "Advanced Clinical Research",
        "tags": ["oncology", "immunotherapy", "CAR-T"]
    }
    ```
    
    **Returns:**
    Updated team member information with list of fields that were changed
    """
    # Set the member_id from path parameter
    update_data.member_id = member_id
    update_data.user_id = user_context['user_id']
    update_data.active_org_id = user_context['active_org_id']

    return await handler_profile_sites_update_team_member(update_data, db)


@with_rate_limit(requests=50, window=60)  # 50 member deletions per minute
@profile_sites_router.delete("/{profile_id}/team-members/{member_id}", summary="Delete a site team member")
@with_cache_invalidation(keys=["profile/site/team_members"], invalidation_keys=["profile_id"])
async def delete_site_team_member(
    user_context: OrgAdminContext,
    profile_id: str,
    member_id: int,
    db: DBSession
):
    """
    Delete a team member from a site.

    **Parameters:**
    - **profile_id**: Profile ID of the site (for validation and cache invalidation)
    - **member_id**: ID of the team member to delete

    **Warning:**
    This action permanently removes the team member from the database.
    This operation cannot be undone.

    **Returns:**
    Confirmation of deletion with basic information about the deleted member
    (ID, display_name, role, and site_id)

    **Example Response:**
    ```json
    {
        "status": "success",
        "message": "Site team member deleted successfully",
        "data": {
            "deleted_member": {
                "id": 123,
                "display_name": "Dr. John Smith",
                "full_name": "John Michael Smith",
                "role": "Principal Investigator",
                "site_id": 456
            }
        }
    }
    ```
    """
    # Create form with member_id
    form = DeleteSiteMemberForm(
        member_id=member_id,
        user_id=user_context['user_id'],
        active_org_id=user_context['active_org_id'],
    )

    # Execute the handler and return result
    # Cache invalidation handled automatically by decorator
    return await handler_delete_site_team_member(form, db)


# -----------------------------------------
# Site Trials
# -----------------------------------------

@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@profile_sites_router.get("/{profile_id}/trials", summary="List visible trials from a site (Public)")
@with_cache(key="profile/site/trials", invalidation_keys=["profile_id"])
async def list_trials_from_site(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: Optional[str] = Query("start_date", description="Field to sort by"),
    sort_dir: Optional[str] = Query("desc", description="Sort direction (asc or desc)"),
    nct_id: Optional[str] = Query(None, description="Filter by specific NCT ID")
):
    """
    Get visible trials for a site (public endpoint).
    
    **Public Access:**
    - This endpoint is publicly accessible (no authentication required)
    - Only returns trials marked as visible (show_visible=True)
    - Hidden trials are excluded from results
    
    **Parameters:**
    - **profile_id**: Profile ID of the site
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)
    - **sort_by**: Field to sort by (title, recruitment_status, start_date, completion_date, phase)
    - **sort_dir**: Sort direction (asc or desc)
    - **nct_id**: Optional filter for specific NCT ID
    
    **Returns:**
    Detailed trial information including:
    - Basic trial details (NCT ID, title, sponsors, identifiers)
    - Recruitment and study status
    - Dates (start, completion)
    - Study details (type, phase)
    - Conditions
    - Contact information (central, facility, investigators)
    - Pagination metadata
    """
    # Create the form request with show_visible=True for public access
    form = SiteDetailTrialsRequest(
        profile_id=profile_id,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        },
        nct_id=nct_id,
        show_visible=True  # Only show visible trials for public
    )
    return await handler_get_site_trials(form, db)


@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@profile_sites_router.get("/{profile_id}/trials/manage", summary="List all trials for site management (Admin)")
@with_cache(key="profile/site/trials/manage", invalidation_keys=["profile_id", "show_visible"])
async def manage_site_trials(
    user_context: OrgViewerContext,
    profile_id: str,
    db: DBSession,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: Optional[str] = Query("start_date", description="Field to sort by"),
    sort_dir: Optional[str] = Query("desc", description="Sort direction (asc or desc)"),
    nct_id: Optional[str] = Query(None, description="Filter by specific NCT ID"),
    show_visible: Optional[bool] = Query(None, description="Filter by visibility: True=visible only, False=hidden only, None=all")
):
    """
    Get all trials for site management (admin endpoint).
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **profile_id**: Profile ID of the site
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)
    - **sort_by**: Field to sort by (title, recruitment_status, start_date, completion_date, phase)
    - **sort_dir**: Sort direction (asc or desc)
    - **nct_id**: Optional filter for specific NCT ID
    - **show_visible**: Filter by visibility (True=visible only, False=hidden only, None=all trials)
    
    **Returns:**
    Detailed trial information including:
    - All trial details (visible and hidden based on filter)
    - Visibility flags (is_visible, from_user)
    - Full trial metadata
    - Pagination metadata
    
    **Use Cases:**
    - List all trials (show_visible=None): See everything for editing
    - List visible trials (show_visible=True): Preview public view
    - List hidden trials (show_visible=False): Review what's hidden
    """
    # Create the form request - defaults to showing all trials if not specified
    form = SiteDetailTrialsRequest(
        profile_id=profile_id,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        },
        nct_id=nct_id,
        show_visible=show_visible  # Allow filtering by visibility
    )
    return await handler_get_site_trials(form, db)


@with_rate_limit(requests=120, window=60)  # 120 trial additions per minute
@profile_sites_router.post("/{profile_id}/trials", summary="Add a trial to a site")
@with_cache_invalidation(keys=["profile/site/trials", "profile/site/trials/manage", "profile/site/info"], invalidation_keys=["profile_id"])
async def add_site_trial(
    user_context: OrgAdminContext,
    profile_id: str,
    form: AddSiteTrialForm,
    db: DBSession
):
    """
    This endpoint handles the addition of a new trial to an existing site by processing
    the provided form data and interacting with the database through the trial addition handler.

    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site

    Args:
        profile_id: Profile ID of the site to add the trial to
        form (AddSiteTrialForm): Form containing trial data to be added to the site
        db (DBSession): Database session for handling database operations

    Returns:
        The result from the trial addition handler, typically containing the newly created
        trial information or confirmation of successful addition

    Raises:
        Any exceptions that may be raised by the handler_trial_addition function during
        the trial creation process
    """
    return await handler_trial_addition(form, db)


@with_rate_limit(requests=120, window=60)  # 120 trial deletions per minute
@profile_sites_router.delete("/{profile_id}/trials/{trial_id}", summary="Delete a trial from a site")
@with_cache_invalidation(keys=["profile/site/trials", "profile/site/trials/manage", "profile/site/info"], invalidation_keys=["profile_id"])
async def delete_site_trial(
    user_context: OrgAdminContext,
    profile_id: str,
    trial_id: int,
    db: DBSession
):
    """
    This endpoint handles the deletion of a trial from an existing site by processing
    the provided form data and interacting with the database through the trial deletion handler.

    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site

    Args:
        profile_id: Profile ID of the site to delete the trial from
        trial_id: ID of the trial to delete
        db (DBSession): Database session for handling database operations

    Returns:
        The result from the trial deletion handler, typically containing confirmation of successful deletion

    Raises:
        Any exceptions that may be raised by the handler_trial_deletion function during
        the trial deletion process
    """
    form = DeleteSiteTrialForm(trial_id=trial_id)
    return await handler_trial_deletion(form, db)


# -----------------------------------------
# Managing Organizations
# -----------------------------------------
@with_rate_limit(requests=50, window=60)
@profile_sites_router.get("/{profile_id}/managing_orgs", summary="Get organizations managing a site")
@with_cache(key="profile/site/managing_orgs", invalidation_keys=["profile_id"],ttl=3600)  # Cache for 1 hour
async def get_site_managing_orgs(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page")
):
    """
    Get a paginated list of organizations that manage this site.

    **Public Access:**
    - Only returns associations where is_public=True

    **Parameters:**
    - **profile_id**: Profile ID of the site
    - **page**: Page number (0-based indexing)
    - **limit**: Number of items per page (max 100)

    **Returns:**
    Paginated list of managing organizations with association metadata (tags, notes, is_public)
    """
    request = SiteManagingOrgsRequest(
        profile_id=profile_id,
        page=page,
        limit=limit,
        public_only=True
    )
    return await handler_get_site_managing_orgs(request, db)


# -----------------------------------------
# Toggle Org Association is_public (Site Manage Side)
# -----------------------------------------
@with_rate_limit(requests=100, window=60)
@profile_sites_router.patch("/{profile_id}/org_association_is_public", summary="Toggle is_public for an org-site association")
async def toggle_site_org_association_is_public(
    user_context: OrgAdminContext,
    profile_id: str,
    db: DBSession,
    org_id: int = Query(..., description="ID of the organization whose association to update"),
    is_public: bool = Query(..., description="Whether the association should be publicly visible")
):
    """
    Toggle the is_public flag on an org-site association from the site's perspective.

    **Authentication Required:**
    - Requires org admin role

    **Parameters:**
    - **profile_id**: Profile ID of the site
    - **org_id**: Organization ID of the association to update
    - **is_public**: Boolean — whether the association should appear on the public org profile
    """
    import logging
    from sqlalchemy import select
    from common.sqlalchemy_models.user.org import Organization
    from common.cache.route_cache import invalidate_cache_for_entities
    from common.cache.redis_config import get_redis_client
    _logger = logging.getLogger(__name__)

    form = ToggleOrgSiteIsPublicForm(org_id=org_id, profile_id=profile_id, is_public=is_public)
    result = await handler_toggle_org_site_is_public(form, db)

    # Resolve org profile_id while DB session is still open
    org_pid_row = await db.execute(
        select(Organization.profile_id).where(Organization.id == org_id)
    )
    org_profile_id = org_pid_row.scalar_one_or_none()

    try:
        redis = await get_redis_client()
        await invalidate_cache_for_entities(
            keys=["profile/site/managing_orgs"],
            invalidation_params={"profile_id": profile_id},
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
                invalidation_params={"active_org_id": org_id},
                redis=redis
            )
    except Exception as e:
        _logger.error(f"Cache invalidation failed for toggle_site_org_association_is_public: {e}")

    return result
