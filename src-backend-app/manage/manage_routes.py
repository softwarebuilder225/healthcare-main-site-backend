from fastapi import APIRouter, Query, Depends
from typing import Dict, Any, List, Optional, Annotated


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_current_user_id, get_optional_user_active_org_id
from common.models.api_models   import StandardResponse, ResponseStatus



# Claim Site Handlers
from manage.claim_register_requests.claim_site.handler_manage_claim_site_add            import handler as add_claim_site_handler, AddClaimSiteForm
from manage.claim_register_requests.claim_site.handler_manage_claim_site_list           import handler as list_claim_sites_handler, ListClaimSiteForm
from manage.claim_register_requests.claim_site.handler_manage_claim_site_delete         import handler as delete_claim_site_handler, DeleteClaimSiteForm
from manage.claim_register_requests.claim_site.handler_manage_claim_site_update         import handler as update_claim_site_handler, UpdateClaimSiteForm

# Register Site Handlers
from manage.claim_register_requests.register_site.handler_manage_register_site_add      import handler as add_register_site_handler, CreateSiteRegistrationForm
from manage.claim_register_requests.register_site.handler_manage_register_site_list     import handler as list_register_sites_handler, ListRegisterSiteForm
from manage.claim_register_requests.register_site.handler_manage_register_site_delete   import handler as delete_register_site_handler, DeleteRegisterSiteForm
from manage.claim_register_requests.register_site.handler_manage_register_site_update   import handler as update_register_site_handler, UpdateRegisterSiteForm

from manage.create_site.handler_create_site                                             import create_site_handler

# Request Workflow Handlers
from manage.claim_register_requests.request_workflow.handler_manage_request_approve     import handler as approve_request_handler, SiteOwnershipApproveForm, RequestType
from manage.claim_register_requests.request_workflow.handler_manage_request_reject      import handler as reject_request_handler, SiteOwnershipRejectForm

# Site Questions Handlers
from manage.site_questions.handler_manage_site_data_questions_add                       import add_question_group_handler, add_question_handler, AddQuestionGroupForm, AddQuestionForm
from manage.site_questions.handler_manage_site_data_questions_delete                    import delete_question_group_handler, delete_question_handler, DeleteQuestionGroupForm, DeleteQuestionForm
from manage.site_questions.handler_manage_site_data_questions_list                      import list_question_groups_handler, list_questions_handler, ListQuestionGroupsForm, ListQuestionsForm
from manage.site_questions.handler_manage_site_data_questions_update                    import update_question_group_handler, update_question_handler, UpdateQuestionGroupForm, UpdateQuestionForm

# Kitsa Admin Organization Management Handlers
from manage.orgs.handler_get_organizations                                              import handler as get_orgs_handler, GetOrganizationsForm
from manage.orgs.handler_create_organization                                            import handler as create_org_handler, CreateOrgForm
from manage.orgs.handler_update_organization                                            import handler as update_org_handler, UpdateOrgForm
from manage.orgs.handler_delete_organization                                            import handler as delete_org_handler, DeleteOrgForm
from manage.users.handler_get_org_users                                                 import handler as get_org_users_handler, GetOrgUsersForm
from manage.users.handler_manage_org_users                                              import (
                                                                                            handler_add_user            as add_user_handler     , AddUserToOrgForm,
                                                                                            handler_update_user_role    as update_role_handler  , UpdateUserRoleForm,
                                                                                            handler_remove_user         as remove_user_handler  , RemoveUserFromOrgForm
                                                                                        )
from manage.users.handler_get_user                                                      import handler as get_user_handler
from manage.users.handler_update_user                                                   import handler as update_user_handler , UpdateUserForm


# Create router with prefix and tag
manage_router = APIRouter()

UserID          = Annotated[int, Depends(get_current_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]

# -----------------------------------------
# Claim Site Management
# -----------------------------------------
@manage_router.post("/claim-site/add")
async def add_claim_site(
    claim_site_data: AddClaimSiteForm,
    user_id: UserID,
    db: DBSession
):
    """Create a new claim site request"""
    # Set the user_id in the form
    claim_site_data.user_id = user_id
    return await add_claim_site_handler(claim_site_data, db)


@manage_router.get("/claim-site/list")
async def get_claim_sites(
    db      : DBSession,
    name    : Optional[str] = Query(None, description="Filter by name (partial match)"),
    status  : Optional[str] = Query(None, description="Filter by status (new_request, in_review, approved, rejected)"),
    tags    : Optional[List[str]] = Query(None, description="Filter by tags (must contain all specified tags)"),
    notes   : Optional[str] = Query(None, description="Filter by notes (partial match)"),
    page    : int = Query(0, description="Page number (0-based)"),
    limit   : int = Query(20, description="Max number of results"),
    sort_by : str = Query("created_at", description="Sort field"),
    sort_dir: str = Query("desc", description="Sort direction (asc/desc)")
):
    """
    Get claim sites with optional filtering
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name, created_at, status, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **name**: Filter by name (partial match)
    - **status**: Filter by status (new_request, in_review, approved, rejected)
    - **tags**: Filter by tags (must contain all specified tags)
    - **notes**: Filter by notes (partial match)
    """
    
    # Create the form object with the request parameters
    form = ListClaimSiteForm(
        name=name,
        status=status,
        tags=tags,
        notes=notes,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_claim_sites_handler(form, db)


@manage_router.put("/claim-site/update/{claim_site_id}")
async def update_claim_site(
    update_data: UpdateClaimSiteForm,
    claim_site_id: int,
    db: DBSession
):
    """
    Update a claim site's information
    
    - **claim_site_id**: Claim site ID to update
    - **status**: Optional status to update
    - **tags**: Optional tags to update
    - **notes**: Optional notes to update
    """
    update_data.claim_site_id = claim_site_id
    
    return await update_claim_site_handler(update_data, db)


@manage_router.delete("/claim-site/delete/{claim_site_id}")
async def delete_claim_site(
    claim_site_id: int,
    db: DBSession
):
    """
    Delete a claim site by its ID
    
    - **claim_site_id**: Claim site ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteClaimSiteForm(
        claim_site_id=claim_site_id
    )
    
    return await delete_claim_site_handler(form, db)

# -----------------------------------------
# Register Site Management
# -----------------------------------------

@manage_router.post("/register-site/add", summary="Register a New Site")
async def add_register_site(
    form: CreateSiteRegistrationForm,
    user_id: UserID,
    db: DBSession
) -> StandardResponse:
    """
    Register a new site in the system.
    
    - **form**: The site registration form data
    - **user_id**: ID of the user creating the request
    """
    # Set the user_id in the form
    form.user_id = user_id
    return await add_register_site_handler(form, db)


@manage_router.get("/register-site/list", summary="Get Site Registration Requests")
async def get_register_sites(
    db              : DBSession,
    site_name       : Optional[str] = Query(None, description="Filter by site name (partial match)"),
    contact_email   : Optional[str] = Query(None, description="Filter by contact email (partial match)"),
    contact_name    : Optional[str] = Query(None, description="Filter by contact name (partial match)"),
    site_city       : Optional[str] = Query(None, description="Filter by site city (partial match)"),
    site_state      : Optional[str] = Query(None, description="Filter by site state (partial match)"),
    site_country    : Optional[str] = Query(None, description="Filter by site country (partial match)"),
    status          : Optional[str] = Query(None, description="Filter by status (new_request, in_review, approved, rejected)"),
    tags            : Optional[List[str]] = Query(None, description="Filter by tags (must contain all specified tags)"),
    notes           : Optional[str] = Query(None, description="Filter by notes (partial match)"),
    search_query    : Optional[str] = Query(None, description="Search across multiple fields"),
    page            : int = Query(0, description="Page number (0-based)"),
    limit           : int = Query(20, description="Max number of results"),
    sort_by         : str = Query("created_at", description="Sort field"),
    sort_dir        : str = Query("desc", description="Sort direction (asc/desc)")
):
    """
    Get a paginated list of site registration requests with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (site_name, created_at, status, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **site_name**: Filter by site name (partial match)
    - **contact_email**: Filter by contact email (partial match)
    - **contact_name**: Filter by contact name (partial match)
    - **site_city**: Filter by site city (partial match)
    - **site_state**: Filter by site state (partial match)
    - **site_country**: Filter by site country (partial match)
    - **status**: Filter by status (new_request, in_review, approved, rejected)
    - **tags**: Filter by tags (must contain all specified tags)
    - **notes**: Filter by notes (partial match)
    - **search_query**: Search across multiple fields
    """
    
    # Create the form object with the request parameters
    form = ListRegisterSiteForm(
        site_name=site_name,
        contact_email=contact_email,
        contact_name=contact_name,
        site_city=site_city,
        site_state=site_state,
        site_country=site_country,
        status=status,
        tags=tags,
        notes=notes,
        search_query=search_query,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_register_sites_handler(form, db)


@manage_router.put("/register-site/update/{register_site_id}", summary="Update Site Registration Request")
async def update_register_site(
    update_data: UpdateRegisterSiteForm,
    register_site_id: int,
    db: DBSession
):
    """
    Update a site registration request's information
    
    - **register_site_id**: Site registration request ID to update
    - **status**: Optional status to update
    - **tags**: Optional tags to update
    - **notes**: Optional notes to update
    """
    update_data.request_id = register_site_id
    
    return await update_register_site_handler(update_data, db)


@manage_router.delete("/register-site/delete/{register_site_id}", summary="Delete Site Registration Request")
async def delete_register_site(
    register_site_id: int,
    db: DBSession
):
    """
    Delete a site registration request by its ID
    
    - **register_site_id**: Site registration request ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteRegisterSiteForm(
        request_id=register_site_id
    )
    
    return await delete_register_site_handler(form, db)


@manage_router.post("/register-site/create-site/{request_id}", summary="Create Site from Registration Request")
async def create_site_from_registration(
    request_id: int,
    user_id: UserID,
    db: DBSession
) -> StandardResponse:
    """
    Create a new site based on an existing site registration request.
    
    - **request_id**: ID of the site registration request to create the site from
    - **user_id**: ID of the user creating the site
    """
    return await create_site_handler(request_id, db, user_id)

# -----------------------------------------
# Request Workflow Management
# -----------------------------------------

@manage_router.put("/{request_type}/approve/{request_id}", summary="Approve Site Ownership Request")
async def approve_site_ownership_request(
    approve_data: SiteOwnershipApproveForm,
    request_type: RequestType,
    request_id: int,
    user_id: UserID,
    db: DBSession
) -> StandardResponse:
    """
    Approve a site ownership request (claim or register).
    
    - **request_type**: Type of request ('claim' or 'register')
    - **request_id**: ID of the site ownership request to approve
    - **approve_data**: Form containing approval details (site_id, org_id)
    """
    # Set the request_id, request_type, and user_id in the form
    approve_data.request_id = request_id
    approve_data.request_type = request_type
    approve_data.user_id = user_id
    
    return await approve_request_handler(approve_data, db)


@manage_router.put("/{request_type}/reject/{request_id}", summary="Reject Site Ownership Request")
async def reject_site_ownership_request(
    reject_data: SiteOwnershipRejectForm,
    request_type: RequestType,
    request_id: int,
    user_id: UserID,
    db: DBSession
) -> StandardResponse:
    """
    Reject a site ownership request (claim or register).
    
    - **request_type**: Type of request ('claim' or 'register')
    - **request_id**: ID of the site ownership request to reject
    - **reject_data**: Form containing rejection details (rejection_reason)
    """
    # Set the request_id, request_type, and user_id in the form
    reject_data.request_id = request_id
    reject_data.request_type = request_type
    reject_data.user_id = user_id
    
    return await reject_request_handler(reject_data, db)

# -----------------------------------------
# Site Question Groups Management
# -----------------------------------------

@manage_router.post("/site-questions/groups/add", summary="Add Question Group")
async def add_question_group(
    form: AddQuestionGroupForm,
    db: DBSession
) -> StandardResponse:
    """
    Add a new question group.
    
    - **form**: The question group form data
    """
    return await add_question_group_handler(form, db)


@manage_router.get("/site-questions/groups/list", summary="List Question Groups")
async def get_question_groups(
    db              : DBSession,
    name            : Optional[str] = Query(None, description="Filter by name (partial match)"),
    label           : Optional[str] = Query(None, description="Filter by label (partial match)"),
    is_active       : Optional[bool] = Query(None, description="Filter by active status"),
    is_public       : Optional[bool] = Query(None, description="Filter by public status"),
    page            : int = Query(0, description="Page number (0-based)"),
    limit           : int = Query(20, description="Max number of results"),
    sort_by         : str = Query("order", description="Sort field"),
    sort_dir        : str = Query("asc", description="Sort direction (asc/desc)")
) -> StandardResponse:
    """
    Get a paginated list of question groups with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name, order, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **name**: Filter by name (partial match)
    - **label**: Filter by label (partial match)
    - **is_active**: Filter by active status
    - **is_public**: Filter by public status
    """
    
    # Create the form object with the request parameters
    form = ListQuestionGroupsForm(
        name=name,
        label=label,
        is_active=is_active,
        is_public=is_public,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_question_groups_handler(form, db)


@manage_router.put("/site-questions/groups/update/{question_group_id}", summary="Update Question Group")
async def update_question_group(
    update_data: UpdateQuestionGroupForm,
    question_group_id: int,
    db: DBSession
) -> StandardResponse:
    """
    Update a question group's information
    
    - **question_group_id**: Question group ID to update
    - **name**: Optional name to update
    - **label**: Optional label to update
    - **order**: Optional order to update
    - **is_active**: Optional active status to update
    - **is_public**: Optional public status to update
    """
    update_data.question_group_id = question_group_id
    
    return await update_question_group_handler(update_data, db)


@manage_router.delete("/site-questions/groups/delete/{question_group_id}", summary="Delete Question Group")
async def delete_question_group(
    question_group_id: int,
    db: DBSession
) -> StandardResponse:
    """
    Delete a question group by its ID (also deletes all associated questions)
    
    - **question_group_id**: Question group ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteQuestionGroupForm(
        question_group_id=question_group_id
    )
    
    return await delete_question_group_handler(form, db)

# -----------------------------------------
# Site Questions Management
# -----------------------------------------

@manage_router.post("/site-questions/add", summary="Add Question")
async def add_question(
    form: AddQuestionForm,
    db: DBSession
) -> StandardResponse:
    """
    Add a new question.
    
    - **form**: The question form data
    """
    return await add_question_handler(form, db)


@manage_router.get("/site-questions/list", summary="List Questions")
async def get_questions(
    db                  : DBSession,
    question_group_id   : Optional[int] = Query(None, description="Filter by question group ID"),
    name                : Optional[str] = Query(None, description="Filter by name (partial match)"),
    label               : Optional[str] = Query(None, description="Filter by label (partial match)"),
    category            : Optional[str] = Query(None, description="Filter by category (partial match)"),
    subcategory         : Optional[str] = Query(None, description="Filter by subcategory (partial match)"),
    form_field_type     : Optional[str] = Query(None, description="Filter by form field type"),
    answer_data_type    : Optional[str] = Query(None, description="Filter by answer data type"),
    is_required         : Optional[bool] = Query(None, description="Filter by required status"),
    is_active           : Optional[bool] = Query(None, description="Filter by active status"),
    page                : int = Query(0, description="Page number (0-based)"),
    limit               : int = Query(20, description="Max number of results"),
    sort_by             : str = Query("order", description="Sort field"),
    sort_dir            : str = Query("asc", description="Sort direction (asc/desc)")
) -> StandardResponse:
    """
    Get a paginated list of questions with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name, order, category, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **question_group_id**: Filter by question group ID
    - **name**: Filter by name (partial match)
    - **label**: Filter by label (partial match)
    - **category**: Filter by category (partial match)
    - **subcategory**: Filter by subcategory (partial match)
    - **form_field_type**: Filter by form field type
    - **answer_data_type**: Filter by answer data type
    - **is_required**: Filter by required status
    - **is_active**: Filter by active status
    """
    
    # Create the form object with the request parameters
    form = ListQuestionsForm(
        question_group_id=question_group_id,
        name=name,
        label=label,
        category=category,
        subcategory=subcategory,
        form_field_type=form_field_type,
        answer_data_type=answer_data_type,
        is_required=is_required,
        is_active=is_active,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_questions_handler(form, db)


@manage_router.put("/site-questions/update/{question_id}", summary="Update Question")
async def update_question(
    update_data: UpdateQuestionForm,
    question_id: int,
    db: DBSession
) -> StandardResponse:
    """
    Update a question's information
    
    - **question_id**: Question ID to update
    - **question_group_id**: Optional question group ID to update
    - **name**: Optional name to update
    - **label**: Optional label to update
    - **order**: Optional order to update
    - **category**: Optional category to update
    - **subcategory**: Optional subcategory to update
    - **form_field_type**: Optional form field type to update
    - **answer_data_type**: Optional answer data type to update
    - **is_required**: Optional required status to update
    - **default_value**: Optional default value to update
    - **allow_multiple**: Optional allow multiple flag to update
    - **allowed_values**: Optional allowed values to update
    - **is_active**: Optional active status to update
    """
    update_data.question_id = question_id
    
    return await update_question_handler(update_data, db)


@manage_router.delete("/site-questions/delete/{question_id}", summary="Delete Question")
async def delete_question(
    question_id: int,
    db: DBSession
) -> StandardResponse:
    """
    Delete a question by its ID
    
    - **question_id**: Question ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteQuestionForm(
        question_id=question_id
    )
    
    return await delete_question_handler(form, db)


# -----------------------------------------
# Kitsa Admin Organization Management
# -----------------------------------------
@manage_router.post("/make_org")
async def create_organization(
    org_data: CreateOrgForm, 
    user_id: UserID, 
    db: DBSession
):
    """Create a new organization - requires Kitsa Admin or higher"""
    org_data.user_id = user_id
    return await create_org_handler(org_data, db)


@manage_router.get("/get_orgs")
async def get_organizations(
    user_id: UserID,
    db: DBSession,
    module: str = Query(..., description="Module name to get whether to return all organizations or user-specific ones"),
    org_uq_id: Optional[str] = Query(None, description="Filter by organization unique ID (partial match)"),
    name: Optional[str] = Query(None, description="Filter by organization name (partial match)"),
    org_type: Optional[str] = Query(None, description="Filter by organization type (sponsor, site, cro, smo, provider, kitsa)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get organizations with optional filtering - Kitsa Admin / Super admin see all, others see their own organizations

    - **user_id**: ID of the user making the request
    - **org_uq_id**: Filter by organization unique ID (partial match allowed)
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type (sponsor, site, cro, smo, provider, kitsa)
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return (1-100)
    - **kitsa_admin**: Whether user is coming from kitsa_admin page (can see all orgs). Default: False

    """
    
    # Create the form object with the request parameters
    form = GetOrganizationsForm(
        user_id     = user_id,
        module      = module,
        org_uq_id   = org_uq_id,
        name        = name,
        org_type    = org_type,
        page        = page,
        limit       = limit,
    )
    
    return await get_orgs_handler(form, db)


@manage_router.put("/update_org/{org_uq_id}")
async def update_organization(
    user_id: UserID, 
    org_uq_id: str,
    org_data: UpdateOrgForm,
    db: DBSession
):
    """Update an organization - requires Admin or higher in the organization"""
    org_data.org_uq_id = org_uq_id
    org_data.user_id = user_id
    return await update_org_handler(org_data, db)


@manage_router.delete("/delete_org/{org_uq_id}")
async def delete_organization(
    user_id: UserID, 
    org_uq_id: str,
    db: DBSession
):
    """Delete an organization - requires Kitsa Admin or higher"""
    org_data = DeleteOrgForm(
        user_id=user_id,
        org_uq_id=org_uq_id
    )
    return await delete_org_handler(org_data, db)


# -----------------------------------------
# Kitsa Admin User Management
# -----------------------------------------
@manage_router.get("/get_org_users", summary="Get Organization Users")
async def get_organization_users(
    user_id         : UserID,
    active_org_id   : ActiveOrgId,
    db              : DBSession,
    role            : Optional[str] = Query(None, description="Filter by role (superadmin, admin, member, viewer)"),
    email           : Optional[str] = Query(None, description="Filter by email (partial match)"),
    name            : Optional[str] = Query(None, description="Filter by name (partial match)"),
    page            : int = Query(0, ge=0, description="Page number (0-based)"),
    limit           : int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get all users across organizations with optional filtering
    - **user_id**: ID of the user making the request
    - **active_org_id**: Currently active organization ID
    
    **Parameters:**
    - **role**: Filter by role (superadmin, admin, member, viewer) - Optional
    - **email**: Filter by email (partial match) - Optional
    - **name**: Filter by name (partial match) - Optional
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 50
    - **kitsa_admin**: Whether user is coming from kitsa_admin page - Default: False
    
    **Returns:**
    Users grouped by organization with pagination metadata
    """
   
    # Create the form object with the request parameters
    form = GetOrgUsersForm(
        user_id         = user_id,
        active_org_id   = active_org_id,
        role            = role,
        email           = email,
        name            = name,
        page            = page,
        limit           = limit
    )
    
    return await get_org_users_handler(form, db)

@manage_router.post("/add_user/{org_uq_id}")
async def add_user_to_org(
    user_id     : UserID, 
    org_uq_id   : str,
    user_data   : AddUserToOrgForm,
    db          : DBSession
):
    """Add a user to organization - requires Admin or higher in the organization"""
    user_data.org_uq_id = org_uq_id
    user_data.user_id   = user_id
    return await add_user_handler(user_data, db)

@manage_router.put("/update_user_role/{org_uq_id}/{target_user_id}")
async def update_user_role(
    user_id         : UserID, 
    org_uq_id       : str,
    target_user_id  : int,
    role_data       : UpdateUserRoleForm,
    db              : DBSession
):
    """Update a user's role in organization - requires Admin or higher in the organization"""
    role_data.user_id           = user_id
    role_data.org_uq_id         = org_uq_id
    role_data.target_user_id    = target_user_id
    return await update_role_handler(role_data, db)

@manage_router.delete("/remove_user/{org_uq_id}/{target_user_id}")
async def remove_user_from_org(
    user_id         : UserID, 
    org_uq_id       : str,
    target_user_id  : int,
    db              : DBSession
):
    """Remove a user from organization - requires Admin or higher in the organization"""
    removal_data = RemoveUserFromOrgForm(
        user_id         = user_id,
        org_uq_id       = org_uq_id,
        target_user_id  = target_user_id,
    )
    return await remove_user_handler(removal_data, db)


@manage_router.get("/get_user_profile/{target_user_id}")
async def admin_get_profile(
    user_id: UserID,
    target_user_id: int,
    db: DBSession
):
    """Get a user's profile - requires appropriate permissions"""
    return await get_user_handler(target_user_id, db)

@manage_router.put("/update_user_profile/{target_user_id}")
async def admin_update_user(
    target_user_id: int,
    user_data: UpdateUserForm,
    user_id: UserID,
    db: DBSession
):
    """
    Admin update of a user's profile - requires Kitsa Admin or higher
    Only superadmins can update superadmin profiles
    """
    user_data.target_user_id = target_user_id
    user_data.user_id = user_id
    return await update_user_handler(user_data, db)
