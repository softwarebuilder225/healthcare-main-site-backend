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

# Protocol Handlers
from manage.protocol.handler_my_protocols_add                                           import handler as add_protocol_handler, CreateProtocolForm
from manage.protocol.handler_my_protocols_delete                                        import handler as delete_protocol_handler, DeleteProtocolForm
from manage.protocol.handler_my_protocols_list                                          import handler as list_protocols_handler, ProtocolListForm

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


# ------------------------------------------------
# My Protocol APIs
# ------------------------------------------------
@manage_router.post("/protocols/add")
async def add_protocol(
    db: DBSession,
    active_org_id: ActiveOrgId,
    user_id: UserID,
    trial_id                   : str = Query(..., description="Trial ID associated with this protocol"),
    protocol_version_name      : str = Query(..., description="Version name for the protocol"),
    protocol_admin_ids         : List[int] = Query(..., description="List of user IDs who are protocol admins"),
    workflow_definition_id     : int = Query(..., description="ID of the workflow definition to use"),
    tags                       : Optional[List[str]] = Query(None, description="Tags for categorization"),
    notes                      : Optional[str] = Query(None, description="Additional notes"),
    trial_title                : Optional[str] = Query(None, description="Title of the trial"),
    conditions                 : Optional[List[str]] = Query(None, description="Medical conditions"),
    background_scientific      : Optional[str] = Query(None, description="Scientific background"),
    trial_rationale            : Optional[str] = Query(None, description="Rationale for the trial"),
    trial_constraints          : Optional[str] = Query(None, description="Constraints for the trial"),
    target_demographic         : Optional[Dict[str, Any]] = Query(None, description="Target demographic details"),
    primary_indication         : Optional[str] = Query(None, description="Primary indication"),
    study_phase                : Optional[str] = Query(None, description="Study phase (Phase I, II, III, IV)"),
    study_type                 : Optional[str] = Query(None, description="Study type (Interventional, Observational)"),
    intervention_model         : Optional[str] = Query(None, description="Intervention model"),
    primary_purpose            : Optional[str] = Query(None, description="Primary purpose of the study"),
    study_design               : Optional[Dict[str, Any]] = Query(None, description="Study design (e.g., Randomized, Observational)")
) -> StandardResponse:
    """Create a new protocol"""
    # Create the form object with the request parameters
    protocol_data = CreateProtocolForm(
        org_id=active_org_id,
        trial_id=trial_id,
        protocol_version_name=protocol_version_name,
        protocol_admin_ids=protocol_admin_ids,
        workflow_definition_id=workflow_definition_id,
        tags=tags,
        notes=notes,
        trial_title=trial_title,
        conditions=conditions,
        background_scientific=background_scientific,
        trial_rationale=trial_rationale,
        trial_constraints=trial_constraints,
        target_demographic=target_demographic,
        primary_indication=primary_indication,
        study_phase=study_phase,
        study_type=study_type,
        intervention_model=intervention_model,
        primary_purpose=primary_purpose,
        study_design=study_design
    )
    return await add_protocol_handler(protocol_data, db)


@manage_router.delete("/protocols/delete/{protocol_id}")
async def delete_protocol(
    protocol_id: int,
    user_id: UserID,
    active_org_id: ActiveOrgId,
    db: DBSession
) -> StandardResponse:
    """Delete a protocol by its ID"""
    form = DeleteProtocolForm(
        protocol_id=protocol_id,
        org_id=active_org_id,
        user_id=user_id
    )
    return await delete_protocol_handler(form, db)


@manage_router.get("/protocols/list")
async def list_protocols(
    user_id: UserID,
    active_org_id: ActiveOrgId,
    db: DBSession,
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    trial_id: Optional[str] = Query(None, description="Filter by trial ID (exact match)"),
    status: Optional[List[str]] = Query(None, description="Filter by protocol statuses", alias="status[]"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags", alias="tags[]"),
    notes: Optional[str] = Query(None, description="Search in notes"),
    page: int = Query(0, description="Page number (0-based)"),
    limit: int = Query(20, description="Max number of results"),
    sort_by: str = Query("created_at", description="Sort field"),
    sort_dir: str = Query("desc", description="Sort direction (asc/desc)")
) -> StandardResponse:
    """Get protocols with optional filtering and pagination"""
    form = ProtocolListForm(
        user_id=user_id,
        org_id=org_id,
        trial_id=trial_id,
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
    return await list_protocols_handler(form, db)
