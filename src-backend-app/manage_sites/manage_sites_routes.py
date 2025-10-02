from fastapi import APIRouter, Depends, Query
from typing import Optional, Annotated, List

from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext

from manage_sites.list.handler_manage_sites_list                                import handler as handler_manage_sites_list, GetOrgSitesForm
from manage_sites.update_trials.handler_manage_sites_update_trials_add          import handler as handler_trial_addition,AddSiteTrialForm
from manage_sites.update_trials.handler_manage_sites_update_trials_delete       import handler as handler_trial_deletion, DeleteSiteTrialForm
from manage_sites.update_trials.handler_manage_sites_update_trials_list         import handler as handler_list_trials, ListTrialsForm
from manage_sites.update_info.handler_update_site_data_contact                  import handler as handler_update_site_contact, UpdateSiteContactForm
from manage_sites.update_qa.handler_update_site_data_qa_def                     import handler as handler_get_qa_definitions, QuestionDefinitionsRequest
from manage_sites.update_qa.handler_update_site_data_update_qa                  import handler as handler_update_site_qa, UpdateSiteQAForm


# Create router with prefix and tag
manage_sites_router = APIRouter()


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

@manage_sites_router.get("/trials/list", summary="List trials from a site")
async def list_trials_from_site(
    db: DBSession,
    site_id: int = Query(..., description="ID of the site to list trials for"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: Optional[str] = Query("start_date", description="Field to sort by"),
    sort_dir: Optional[str] = Query("desc", description="Sort direction (asc or desc)")
):
    """
    This endpoint retrieves a list of trials associated with a specific site.
    
    Args:
        site_id: ID of the site to list trials for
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
        site_id=site_id,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    return await handler_list_trials(form, db)


@manage_sites_router.put("/contact/{site_id}", summary="Update site contact information")
async def update_site_contact(
    site_id: int,
    contact_data: UpdateSiteContactForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Update contact information for a site managed by the active organization.
    
    **Permissions Required:**
    - Must be an admin or superadmin of the organization that manages the site
    
    **Parameters:**
    - **site_id**: ID of the site to update contact information for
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
    contact_data.site_id = site_id
    contact_data.active_org_id = active_org_id
    
    return await handler_update_site_contact(contact_data, db)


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


@manage_sites_router.put("/qa/{site_id}", summary="Update site Q&A information")
async def update_site_qa(
    site_id: int,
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
    qa_data.site_id = site_id
    qa_data.active_org_id = active_org_id
    
    return await handler_update_site_qa(qa_data, db)