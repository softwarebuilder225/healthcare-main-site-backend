from fastapi import APIRouter, Depends, Query
from typing import Optional, Annotated, List

from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext
from common.cache.route_cache   import with_cache_invalidation
from common.security            import with_rate_limit

from manage_sites.list.handler_manage_sites_list                                import handler as handler_manage_sites_list, GetOrgSitesForm
from manage_sites.update_trials.handler_manage_sites_update_trials_add          import handler as handler_trial_addition,AddSiteTrialForm
from manage_sites.update_trials.handler_manage_sites_update_trials_delete       import handler as handler_trial_deletion, DeleteSiteTrialForm
from manage_sites.update_trials.handler_manage_sites_update_trials_list         import handler as handler_list_trials, ListTrialsForm
from manage_sites.update_info.handler_update_site_data_contact                  import handler as handler_update_site_contact, UpdateSiteContactForm
from manage_sites.update_info.handler_update_site_profile_id                    import handler as handler_update_site_profile_id, UpdateSiteProfileForm
from manage_sites.update_qa.handler_update_site_data_qa_def                     import handler as handler_get_qa_definitions, QuestionDefinitionsRequest
from manage_sites.update_qa.handler_update_site_data_update_qa                  import handler as handler_update_site_qa, UpdateSiteQAForm

from manage_sites.update_team_members.handler_create_site_team_member           import handler as handler_create_site_team_member, CreateSiteMemberForm
from manage_sites.update_team_members.handler_update_site_team_member           import handler as handler_update_site_team_member, UpdateSiteMemberForm
from manage_sites.update_team_members.handler_delete_site_team_member           import handler as handler_delete_site_team_member, DeleteSiteMemberForm

from manage_sites.update_google_maps.fetch.handler_get_location_data_google_maps        import handler as handler_get_location_data_google_maps, GetLocationDataGoogleMapsForm, GoogleMapsDataResponse
from manage_sites.update_google_maps.sync.handler_update_site_data_google_maps          import handler as handler_sync_site_data_google_maps, SyncGoogleMapsDataForm

# Create router with prefix and tag
manage_sites_router = APIRouter()


@with_rate_limit(requests=100, window=60)  # 100 requests per minute for authenticated management
@manage_sites_router.get("/list", summary="Get Sites managed by the active organization")
async def get_managed_sites(
    user_context        : CurrentUserContext,
    db                  : DBSession,
    page                : int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit               : int = Query(20, ge=1, le=100, description="Number of items per page"),
    
    # Organization site specific filters
    search              : Optional[str] = Query(None, description="Search in site name, address, or organization notes"),
    tags                : Optional[List[str]] = Query(None, description="Filter by organization tags (finds records containing any of these tags)"),
    
    # Location filters
    city                : Optional[str] = Query(None, description="Filter by city"),
    state               : Optional[str] = Query(None, description="Filter by state"),
    zip                 : Optional[str] = Query(None, description="Filter by ZIP code"),
    country             : Optional[str] = Query(None, description="Filter by country"),
    
    # Trial-centric filters (same as saved sites)
    nlq                 : Optional[str] = Query(None, description="Natural language query for filtering sites"),
    conditions          : Optional[List[str]] = Query(None, description="List of medical conditions to filter by"),
    sponsors            : Optional[List[str]] = Query(None, description="List of sponsors to filter by"),
    recruit_status      : Optional[str] = Query(None, description="Trial recruitment status to filter by"),
    facility_name       : Optional[str] = Query(None, description="Filter by facility name (partial match)"),
    nct_id              : Optional[str] = Query(None, description="Filter by NCT ID (partial match)"),
):
    """
    Get a paginated list of sites managed by the active organization with comprehensive filtering options.
    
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
    active_org_id = user_context["active_org_id"]
    
    # Create the form object with all the filters
    filters = GetOrgSitesForm(
        org_id=active_org_id,
        user_id=user_id,
        page=page,
        limit=limit,
        search=search,
        tags=tags,
        city=city,
        state=state,
        zip=zip,
        country=country,
        nlq=nlq,
        conditions=conditions,
        sponsors=sponsors,
        recruit_status=recruit_status,
        facility_name=facility_name,
        nct_id=nct_id,
    )
    
    return await handler_manage_sites_list(filters, db)


@with_cache_invalidation(keys=["site_detail/trials"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=120, window=60)  # 120 trial additions per minute
@manage_sites_router.post("/trials/add", summary="Add a trial to a site")
async def add_site_trial(
    form: AddSiteTrialForm,
    db: DBSession
):
    """
    This endpoint handles the addition of a new trial to an existing site by processing
    the provided form data and interacting with the database through the trial addition handler.

    Args:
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

@with_cache_invalidation(keys=["site_detail/trials"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=120, window=60)  # 120 trial deletions per minute
@manage_sites_router.post("/trials/delete", summary="Delete a trial from a site")
async def delete_site_trial(
    form: DeleteSiteTrialForm,
    db: DBSession
):
    """
    This endpoint handles the deletion of a trial from an existing site by processing
    the provided form data and interacting with the database through the trial deletion handler.

    Args:
        form (DeleteSiteTrialForm): Form containing trial data to be deleted from the site
        db (DBSession): Database session for handling database operations

    Returns:
        The result from the trial deletion handler, typically containing confirmation of successful deletion

    Raises:
        Any exceptions that may be raised by the handler_trial_deletion function during
        the trial deletion process
    """
    return await handler_trial_deletion(form, db)

@with_rate_limit(requests=120, window=60)  # 120 requests per minute
@manage_sites_router.get("/trials/list", summary="List trials from a site")
async def list_trials_from_site(
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the site to list trials for"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: Optional[str] = Query("start_date", description="Field to sort by"),
    sort_dir: Optional[str] = Query("desc", description="Sort direction (asc or desc)")
):
    """
    This endpoint retrieves a list of trials associated with a specific site.
    
    Args:
        profile_id: Profile ID of the site to list trials for
        page: Page number (0-based indexing)
        limit: Number of items per page
        db: Database session for handling database operations

    Returns:
        A list of trials associated with the specified site with pagination

    Raises:
        Any exceptions that may be raised by the handler_list_trials function during the retrieval process
    """
    # Create the form request
    form = ListTrialsForm(
        profile_id=profile_id,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    return await handler_list_trials(form, db)


@with_cache_invalidation(keys=["site_detail/*"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 profile updates per minute
@manage_sites_router.put("/profile/{profile_id}", summary="Update site profile_id")
async def update_site_profile(
    profile_id: str,
    profile_data: UpdateSiteProfileForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Update profile_id (URL slug) for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    - OR must be a Kitsa admin/superadmin
    
    **Parameters:**
    - **profile_id**: Current profile ID of the site to update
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
    profile_data.current_profile_id = profile_id  # Pass current profile_id
    profile_data.active_org_id = active_org_id
    
    return await handler_update_site_profile_id(profile_data, db)


@with_cache_invalidation(keys=["site_detail/info", "site_detail/simplified"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 contact updates per minute
@manage_sites_router.put("/contact/{profile_id}", summary="Update site contact information")
async def update_site_contact(
    profile_id: str,
    contact_data: UpdateSiteContactForm,
    user_context: CurrentUserContext,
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
    
    return await handler_update_site_contact(contact_data, db)


@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@manage_sites_router.get("/qa/definitions", summary="Get question definitions for site Q&A form")
async def get_qa_definitions(
    user_context: CurrentUserContext,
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


@with_cache_invalidation(keys=["site_detail/qa", "site_detail/info"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 QA updates per minute
@manage_sites_router.put("/qa/{profile_id}", summary="Update site Q&A information")
async def update_site_qa(
    profile_id: str,
    qa_data: UpdateSiteQAForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Update Q&A information for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    - OR must be a Kitsa admin/superadmin
    
    **Parameters:**
    - **site_id**: ID of the site to update Q&A for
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
    
    return await handler_update_site_qa(qa_data, db)

@with_cache_invalidation(keys=["site_detail/team_members"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 member creations per minute
@manage_sites_router.post("/team-members/create", summary="Create a new site team member")
async def create_site_team_member(
    form: CreateSiteMemberForm,
    user_context: CurrentUserContext,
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
            "profile_id": "clinical-resear-philadelph-pennsylvania-f7b195",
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

    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']

    return await handler_create_site_team_member(form, db)

@with_cache_invalidation(keys=["site_detail/team_members"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 member updates per minute
@manage_sites_router.put("/team-members/{member_id}", summary="Update an existing site team member")
async def update_site_team_member(
    member_id: int,
    update_data: UpdateSiteMemberForm,
    user_context: CurrentUserContext,
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the site (for cache invalidation)")
):
    """
    Update information for an existing site team member.

    **Parameters:**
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

    return await handler_update_site_team_member(update_data, db)

@with_cache_invalidation(keys=["site_detail/team_members"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=50, window=60)  # 50 member deletions per minute
@manage_sites_router.delete("/team-members/{member_id}", summary="Delete a site team member")
async def delete_site_team_member(
    member_id: int,
    user_context: CurrentUserContext,
    db: DBSession,
    profile_id: str = Query(..., description="Profile ID of the site (for cache invalidation)")
):
    """
    Delete a team member from a site.

    **Parameters:**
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


@with_rate_limit(requests=30, window=60)  # 30 Google Maps requests per minute
@manage_sites_router.post("/google-maps/get-location-data", summary="Get location data from Google Maps", response_model=GoogleMapsDataResponse)
async def get_location_data_google_maps(
    form: GetLocationDataGoogleMapsForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    fetch structured location data for a site using Google Maps data.
    
    **Parameters:**
    - **form**: Form containing Google Maps place ID and other parameters
    
    **Returns:**
    Structured location data including address components, contact info, hours, and more.
    """
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    
    return await handler_get_location_data_google_maps(form, db)


@with_cache_invalidation(keys=["site_detail/*"], invalidation_keys=["profile_id"])
@with_rate_limit(requests=30, window=60)  # 30 sync requests per minute
@manage_sites_router.post("/google-maps/sync-site-data", summary="Sync site data with Google Maps information")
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
    form.user_id = user_context['user_id']
    form.active_org_id = user_context['active_org_id']
    
    return await handler_sync_site_data_google_maps(form, db)