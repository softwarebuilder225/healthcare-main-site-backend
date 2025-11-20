import json
import uuid
import asyncio
from typing import List, Optional
from fastapi import Cookie, APIRouter, Query, Depends, Path, Form, UploadFile, File, Request, WebSocket, WebSocketDisconnect

from common.db.dependencies     import DBSession
from common.auth.dependencies   import (
    CurrentUserContext, OptionalUserContext,
    KitsaAdminContext, KitsaViewerContext, decode_token
)
from common.models.api_models   import StandardResponse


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

from manage.create_site.handler_create_site                                             import handler as create_site_handler, CreateSiteForm

# Request Workflow Handlers
from manage.claim_register_requests.request_workflow.handler_manage_request_approve     import handler as approve_request_handler, SiteOwnershipApproveForm, RequestType
from manage.claim_register_requests.request_workflow.handler_manage_request_reject      import handler as reject_request_handler, SiteOwnershipRejectForm

# Site Questions Handlers
from manage.site_org_questions.handler_manage_site_org_data_questions_add               import add_question_group_handler, add_question_handler, AddQuestionGroupForm, AddQuestionForm
from manage.site_org_questions.handler_manage_site_org_data_questions_delete            import delete_question_group_handler, delete_question_handler, DeleteQuestionGroupForm, DeleteQuestionForm
from manage.site_org_questions.handler_manage_site_org_data_questions_list              import list_question_groups_handler, list_questions_handler, ListQuestionGroupsForm, ListQuestionsForm
from manage.site_org_questions.handler_manage_site_org_data_questions_update            import update_question_group_handler, update_question_handler, UpdateQuestionGroupForm, UpdateQuestionForm

# Kitsa Admin Organization Management Handlers
from manage.orgs.handler_get_organizations                                              import handler as get_orgs_handler, GetOrganizationsForm
from manage.orgs.handler_create_organization                                            import handler as create_org_handler, CreateOrgForm
from manage.orgs.handler_update_organization                                            import handler as update_org_handler, UpdateOrgForm
from manage.orgs.handler_delete_organization                                            import handler as delete_org_handler, DeleteOrgForm
from manage.users.handler_get_org_users                                                 import handler as get_org_users_handler, GetOrgUsersForm
from manage.users.handler_manage_org_users                                              import (
                                                                                            handler_add_user            as add_user_handler     , AddUserToOrgForm,
                                                                                            handler_update_user_role    as update_role_handler  , UpdateUserRoleForm,
                                                                                            handler_remove_user         as remove_org_user_handler  , RemoveUserFromOrgForm
                                                                                        )
from manage.users.handler_get_user                                                      import handler as get_user_handler
from manage.users.handler_update_user                                                   import handler as update_user_handler , UpdateUserForm
from manage.users.handler_remove_user                                                   import handler as remove_user_handler , RemoveUserForm
from manage.users.handler_check_user_email                                              import handler as check_user_email_handler , CheckUserEmailForm


# --------------------------
# Manage Layers
# --------------------------
from manage.layers.access.handler_org_layer_access           import handler as handler_org_layer_access,AdminUpdateOrgLayerAccess
from manage.layers.access.handler_layer_org_access           import handler as handler_layer_org_access, AdminUpdateLayerOrgAccess
from manage.layers.list.handler_layer_group_list_group_centric    import handler as handler_layer_group_list_group_centric, AdminFetchOrgGroups as LayerGroupCentricRequest
from manage.layers.list.handler_layer_group_list_org_centric      import handler as handler_layer_group_list_org_centric, AdminFetchOrgGroupLayers as OrgCentricRequest
from manage.layers.list.handler_layer_group_list_single_org       import handler as handler_layer_group_list_single_org, AdminFetchOrgLayerGroups as SingleOrgRequest

# Manage Apps
# --------------------------
from manage.apps.app_list.handler_manage_apps_list           import handler as list_apps_handler, ListAppsForm
from manage.apps.app_list.handler_manage_apps_add            import handler as add_app_handler, AddAppForm
from manage.apps.app_list.handler_manage_apps_delete         import handler as delete_app_handler, DeleteAppForm
from manage.apps.org_app_access.handler_org_app_access_list import handler as list_org_app_access_handler, ListOrgAppAccessForm
from manage.apps.org_app_access.handler_org_app_access_update import handler as update_org_app_access_handler, AdminUpdateOrgAppAccess

# Manage prescreenings
# --------------------------
from prescreening.dashboard.handler_prescreening_list     import handler as list_prescreening_handler, GetPrescreeningsForm
from prescreening.dashboard.handler_prescreening_update   import handler as update_prescreening_handler, UpdatePreScreeningForm
from prescreening.dashboard.handler_prescreening_delete   import handler as delete_prescreening_handler, DeletePreScreeningForm

# Manage IE
from manage.ie.dashboard.handler_ie_list                import handler as handler_ie_dashboard, KitsaAdminIEDashboardForm
from manage.ie.dashboard.handler_ie_create              import handler as handler_criteria_create, CreateIESourceForm
from manage.ie.dashboard.handler_ie_update              import handler as handler_criteria_update, UpdateIESourceForm
from manage.ie.dashboard.handler_ie_details             import handler as handler_criteria_details, GetIESourceDetailsForm
from manage.ie.dashboard.handler_ie_delete              import handler as handler_criteria_delete, DeleteIESourceForm
from manage.ie.dashboard.handler_ie_org_update          import handler as handler_assign_criteria_to_org, UpdateOrganizationsForm

from manage.ie.utils.utils_websocket                                import websocket_manager, Message
from manage.ie.split.detail.handler_kitsa_admin_ie_split_detail     import handler as handler_ie_split_details, KitsaAdminIESplitDetailForm
from manage.ie.split.generate.handler_kitsa_admin_ie_split_generate import handler as handler_ie_split_generate, handler_send_split_ws_message, IESplitGenerateRequestForm
from manage.ie.split.edit.handler_kitsa_admin_ie_split_edit         import handler as handler_ie_split_update, CriteriaSplitEditForm


# Create router with prefix and tag
manage_router = APIRouter()

# -----------------------------------------
# Claim Site Management
# -----------------------------------------
@manage_router.post("/claim-site/add")
async def add_claim_site(
    claim_site_data: AddClaimSiteForm,
    user_context: OptionalUserContext,
    db: DBSession
):
    """Create a new claim site request"""
    # Set the user_id in the form
    claim_site_data.user_id = user_context["user_id"] if user_context else None
    return await add_claim_site_handler(claim_site_data, db)


@manage_router.get("/claim-site/list")
async def get_claim_sites(
    db      : DBSession,
    user_context: KitsaViewerContext,  # Read access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: OptionalUserContext,
    db: DBSession
) -> StandardResponse:
    """
    Register a new site in the system.
    
    - **form**: The site registration form data
    - **user_id**: ID of the user creating the request
    """
    # Set the user_id in the form
    form.user_id = user_context["user_id"] if user_context else None
    return await add_register_site_handler(form, db)


@manage_router.get("/register-site/list", summary="Get Site Registration Requests")
async def get_register_sites(
    db              : DBSession,
    user_context: KitsaViewerContext,  # Read access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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


@manage_router.post("/create-site", summary="Create Site")
async def create_site(
    form: CreateSiteForm,
    user_context: OptionalUserContext,
    db: DBSession
) -> StandardResponse:
    """
    Create a new site in the system.
    
    - **form**: The create site form data
    - **user_id**: ID of the user creating site
    """
    # Set the user_id in the form
    form.user_id = user_context["user_id"] if user_context else None
    return await create_site_handler(form, db)

# -----------------------------------------
# Request Workflow Management
# -----------------------------------------

@manage_router.put("/{request_type}/approve/{request_id}", summary="Approve Site Ownership Request")
async def approve_site_ownership_request(
    approve_data: SiteOwnershipApproveForm,
    request_type: RequestType,
    request_id: int,
    user_context: CurrentUserContext,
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
    approve_data.user_id = user_context["user_id"]
    
    return await approve_request_handler(approve_data, db)


@manage_router.put("/{request_type}/reject/{request_id}", summary="Reject Site Ownership Request")
async def reject_site_ownership_request(
    reject_data: SiteOwnershipRejectForm,
    request_type: RequestType,
    request_id: int,
    user_context: CurrentUserContext,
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
    reject_data.user_id = user_context["user_id"]
    
    return await reject_request_handler(reject_data, db)

# -----------------------------------------
# Site Question Groups Management
# -----------------------------------------

@manage_router.post("/site-questions/groups/add", summary="Add Question Group")
async def add_question_group(
    form: AddQuestionGroupForm,
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaViewerContext,  # Read access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaViewerContext,  # Read access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Write access for manage routes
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
    user_context: KitsaAdminContext,  # Kitsa admin only
    db: DBSession,
    name: str = Form(...),
    org_type: str = Form(...),
    org_uq_id: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    website: Optional[str] = Form(None),
    logo_url: Optional[str] = Form(None),
    address1: Optional[str] = Form(None),
    address2: Optional[str] = Form(None),
    city: Optional[str] = Form(None),
    state: Optional[str] = Form(None),
    postal_code: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    profile_photo: UploadFile | None = File(None),
):
    """Create a new organization - requires Kitsa Admin or higher.

    Accepts multipart/form-data so binary profile photos can be uploaded.
    """
    form = CreateOrgForm(
        user_id=user_context["user_id"],
        name=name,
        org_type=org_type,
        org_uq_id=org_uq_id,
        description=description,
        website=website,
        logo_url=logo_url,
        address1=address1,
        address2=address2,
        city=city,
        state=state,
        postal_code=postal_code,
        country=country,
        phone=phone,
        email=email,
        profile_photo=profile_photo,
    )
    return await create_org_handler(form, db)


@manage_router.get("/get_orgs")
async def get_organizations(
    user_context: KitsaAdminContext,  # Kitsa admin only
    db: DBSession,
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    name: Optional[str] = Query(None, description="Filter by organization name (partial match)"),
    website: Optional[str] = Query(None, description="Filter by organization Website (partial match)"),
    org_type: Optional[str] = Query(None, description="Filter by organization type (sponsor, site, cro, smo, provider, kitsa)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get organizations with optional filtering

    - **user_id**: ID of the user making the request
    - **org_id**: Filter by organization unique ID (partial match allowed)
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type (sponsor, site, cro, smo, provider, kitsa)
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return (1-100)

    """
    
    # Create the form object with the request parameters
    form = GetOrganizationsForm(
        user_id     = user_context["user_id"],
        org_id      = org_id,
        name        = name,
        website     = website,
        org_type    = org_type,
        page        = page,
        limit       = limit,
    )
    
    return await get_orgs_handler(form, db)


@manage_router.put("/update_org/{org_uq_id}")
async def update_organization(
    user_context: KitsaAdminContext,  # Kitsa admin only 
    org_uq_id: str,
    db: DBSession,
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    website: Optional[str] = Form(None),
    logo_url: Optional[str] = Form(None),
    address1: Optional[str] = Form(None),
    address2: Optional[str] = Form(None),
    city: Optional[str] = Form(None),
    state: Optional[str] = Form(None),
    postal_code: Optional[str] = Form(None),
    country: Optional[str] = Form(None),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    profile_photo: UploadFile | None = File(None),
):
    """Update an organization - REQUIRES KITSA ADMIN PRIVILEGES.

    Accepts multipart/form-data to optionally update the profile photo.
    """
    org_data = UpdateOrgForm(
        user_id=user_context["user_id"],
        org_uq_id=org_uq_id,
        name=name,
        description=description,
        website=website,
        logo_url=logo_url,
        address1=address1,
        address2=address2,
        city=city,
        state=state,
        postal_code=postal_code,
        country=country,
        phone=phone,
        email=email,
        profile_photo=profile_photo,
    )
    return await update_org_handler(org_data, db)


@manage_router.delete("/delete_org/{org_uq_id}")
async def delete_organization(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_uq_id: str,
    db: DBSession
):
    """Delete an organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    org_data = DeleteOrgForm(
        user_id=user_context["user_id"],
        org_uq_id=org_uq_id
    )
    return await delete_org_handler(org_data, db)


# -----------------------------------------
# Kitsa Admin User Management
# -----------------------------------------
@manage_router.get("/get_org_users", summary="Get Organization Users")
async def get_organization_users(
    user_context: OptionalUserContext,
    db: DBSession,
    org_id: Optional[int] = Query(None, description="Filter by specific organization ID. Use 0 for users with no organization."),
    org_uq_id: Optional[str] = Query(None, description="Filter by specific organization unique string ID."),
    role: Optional[str] = Query(None, description="Filter by role (superadmin, admin, member, viewer)"),
    email: Optional[str] = Query(None, description="Filter by email (partial match)"),
    name: Optional[str] = Query(None, description="Filter by name (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get all users across organizations - REQUIRES KITSA ADMIN PRIVILEGES
    """
    form = GetOrgUsersForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        org_uq_id=org_uq_id,
        role=role,
        email=email,
        name=name,
        page=page,
        limit=limit
    )
    
    return await get_org_users_handler(form, db)

@manage_router.post("/add_user/{org_id}")
async def add_user_to_org(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_id: int,
    user_data: AddUserToOrgForm,
    db: DBSession
):
    """Add a user to organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    user_data.org_id = org_id
    user_data.user_id = user_context["user_id"]
    return await add_user_handler(user_data, db)

@manage_router.put("/update_user_role/{org_id}/{target_user_id}")
async def update_user_role(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_id: int,
    target_user_id: int,
    role_data: UpdateUserRoleForm,
    db: DBSession
):
    """Update a user's role in organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    role_data.user_id = user_context["user_id"]
    role_data.org_id = org_id
    role_data.target_user_id = target_user_id
    return await update_role_handler(role_data, db)

@manage_router.delete("/remove_org_user/{org_id}/{target_user_id}")
async def remove_user_from_org(
    user_context: CurrentUserContext, 
    org_id: int,
    target_user_id: int,
    db: DBSession
):
    """Remove a user from organization - Kitsa Admin Level Management"""
    removal_data = RemoveUserFromOrgForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        target_user_id=target_user_id,
    )
    return await remove_org_user_handler(removal_data, db)

@manage_router.get("/get_user_profile/{target_user_id}")
async def admin_get_profile(
    user_context: CurrentUserContext,
    target_user_id: int,
    db: DBSession
):
    """Get a user's profile - Kitsa Admin Level"""
    return await get_user_handler(target_user_id, db)

@manage_router.put("/update_user_profile/{target_user_id}")
async def admin_update_user(
    target_user_id: int,
    user_data: UpdateUserForm,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Admin update of a user's profile - Kitsa Admin Level
    SECURITY: Only Kitsa superadmins can update their own profiles
    """
    user_data.target_user_id = target_user_id
    user_data.user_id = user_context["user_id"]
    return await update_user_handler(user_data, db)

@manage_router.delete("/remove_user/{target_user_id}")
async def admin_remove_user(
    target_user_id: int,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Admin removal of a user from the system - Kitsa Admin Level
    SECURITY: Only Kitsa admins can remove users, superadmins can only remove themselves
    """
    remove_data = RemoveUserForm(
        target_user_id=target_user_id,
        user_id=user_context["user_id"],
    )
    return await remove_user_handler(remove_data, db)

@manage_router.post("/check_user_email", summary="Check if User Email Exists")
async def check_user_email(
    email_data: CheckUserEmailForm,
    user_context: CurrentUserContext,  # Require authentication
    db: DBSession
):
    """
    Check if a user email exists in the system.
    Returns user information if found, otherwise indicates user doesn't exist.
    
    - **email**: Email address to check (required)
    """
    return await check_user_email_handler(email_data, db)


#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Apps
#---------------------------------------------------------

# -----------------------------------------
# App Management
# -----------------------------------------

@manage_router.get("/apps/list", summary="List Apps")
async def list_apps(
    user_context: KitsaViewerContext,  # Read access for manage routes
    db: DBSession,
    name: Optional[str] = Query(None, description="Filter by name (partial match)"),
    description: Optional[str] = Query(None, description="Filter by description (partial match)"),
    category: Optional[List[str]] = Query(None, description="Filter by categories (finds records containing any of these categories)"),
    type: Optional[List[str]] = Query(None, description="Filter by types (finds records containing any of these types)"),
    vendor: Optional[str] = Query(None, description="Filter by vendor (partial match)"),
    is_featured: Optional[bool] = Query(None, description="Filter by featured status"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    is_verified: Optional[bool] = Query(None, description="Filter by verified status"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, created_at, vendor, etc.)"),
    sort_dir: str = Query("asc", description="Sort direction (asc/desc)")
):
    """
    Get a paginated list of apps with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results per page (1-100)
    - **sort_by**: Sort by field (name, created_at, vendor, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **name**: Filter by name (partial match)
    - **description**: Filter by description (partial match)
    - **category**: Filter by categories (array overlap)
    - **type**: Filter by types (array overlap)
    - **vendor**: Filter by vendor (partial match)
    - **is_featured**: Filter by featured status
    - **is_active**: Filter by active status
    - **is_verified**: Filter by verified status
    """
    
    # Create the form object with the request parameters
    form = ListAppsForm(
        name=name,
        description=description,
        category=category,
        type=type,
        vendor=vendor,
        is_featured=is_featured,
        is_active=is_active,
        is_verified=is_verified,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_apps_handler(form, db)


@manage_router.post("/apps/add", summary="Add App")
async def add_app(
    app_data: AddAppForm,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Create a new app in the system.
    
    - **app_data**: The app form data containing all app information
    """
    return await add_app_handler(app_data, db)


@manage_router.delete("/apps/delete/{app_id}", summary="Delete App")
async def delete_app(
    app_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Delete an app from the system.
    
    - **app_id**: ID of the app to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteAppForm(app_id=app_id)
    
    return await delete_app_handler(form, db)


# -----------------------------------------
# Organization App Access Management
# -----------------------------------------

@manage_router.get("/apps/org-access/list", summary="List Organization App Access")
async def list_org_app_access(
    user_context: KitsaViewerContext,  # Read access for manage routes
    db: DBSession,
    app_id: Optional[int] = Query(None, description="Filter by app ID"),
    app_uq_name_id: Optional[str] = Query(None, description="Filter by app unique identifier"),
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    access_level: Optional[str] = Query(None, description="Filter by access level"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags (finds records containing any of these tags)"),
    notes: Optional[str] = Query(None, description="Filter by notes (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Max number of results per page"),
    sort_by: str = Query("org_name", description="Sort by field (org_name, app_name, access_level, etc.)"),
    sort_dir: str = Query("asc", description="Sort direction (asc/desc)")
):
    """
    Get a paginated list of organization app access records with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results per page (1-100)
    - **sort_by**: Sort by field (org_name, app_name, access_level, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **app_id**: Filter by app ID
    - **app_uq_name_id**: Filter by app unique identifier
    - **org_id**: Filter by organization ID
    - **is_active**: Filter by active status
    - **access_level**: Filter by access level (basic, premium, enterprise)
    - **tags**: Filter by tags (finds records containing any of these tags)
    - **notes**: Filter by notes (partial match)
    """
    
    # Create the form object with the request parameters
    form = ListOrgAppAccessForm(
        app_id=app_id,
        app_uq_name_id=app_uq_name_id,
        org_id=org_id,
        is_active=is_active,
        access_level=access_level,
        tags=tags,
        notes=notes,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_org_app_access_handler(form, db)


@manage_router.post("/apps/org-access/update", summary="Update Organization App Access")
async def update_org_app_access(
    access_data: AdminUpdateOrgAppAccess,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Update app access for an organization with detailed per-app configurations.
    
    This endpoint synchronizes the organization's app access by:
    - Creating access for apps in target_apps that don't have access
    - Updating access for apps in target_apps that already have access
    - Removing access for apps not in target_apps that currently have access
    - Validating that the organization and all app IDs exist in the system
    
    Each app in target_apps can have individual configurations for:
    - is_active: Whether the app access is active
    - access_level: Access level (basic, premium, enterprise, etc.)
    - subscription_start/end: Individual subscription periods
    - tags: App-specific access tags
    - notes: App-specific access notes
    - additional_config: Custom configuration per app
    - usage_metrics: Usage tracking per app
    
    - **access_data**: Form containing organization ID and list of app configurations
    """
    access_data.user_id = user_context["user_id"]
    return await update_org_app_access_handler(access_data, db)


#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Layers
#---------------------------------------------------------

@manage_router.get("/layers/list_group_centric", summary="View all layer groups with their organizations")
async def admin_list_layer_groups_centric(
    user_context: CurrentUserContext,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, group_id)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id_list: Optional[List[int]] = Query(None, description="Filter by organization ID - shows only layer groups this org has access to"),
    group_id: Optional[int] = Query(None, description="Filter by specific layer group ID")
):
    """
    View all layer groups in the system with their associated organizations - requires Kitsa Admin or higher
    
    **Layer Group-Centric View**: Returns layer groups as the primary entities, each with a list of organizations that have access to it.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns layer groups with their organization access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, group_id) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id_list**: Filter by organization ID - shows only layer groups this org has access to
    - **group_id**: Filter by specific layer group ID - Optional
    
    **Returns:**
    ```json
    {
      "groups": [
        {
          "id": 1,
          "group_name": "Group A",
          "organizations": [
            {"org_id": 1, "org_name": "Org 1"},
            {"org_id": 2, "org_name": "Org 2"}
          ],
          "organization_count": 2
        }
      ]
    }
    ```
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Construct the filters object (only include non-None values)
    filters = {}
    if org_id_list is not None:
        filters["org_id_list"] = org_id_list
    if group_id is not None:
        filters["group_id"] = group_id
    
    # Create the form object
    form = LayerGroupCentricRequest(
        user_id=user_context["user_id"],
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the layer-centric handler
    return await handler_layer_group_list_group_centric(form, db)


@manage_router.get("/layers/list_org_centric", summary="View all organizations with their layer groups (admin only)")
async def admin_list_orgs_centric(
    user_context: CurrentUserContext,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id_list: Optional[List[int]] = Query(None, description="Filter by organization ID - shows only layer groups this org has access to"),
    group_id: Optional[int] = Query(None, description="Filter by specific layer group ID")
):
    """
    View all organizations in the system with their accessible layer groups - requires Kitsa Admin or higher
    
    **Organization-Centric View**: Returns organizations as the primary entities, each with a list of layer groups they have access to.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns organizations with their layer group access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, group_id) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id_list**: Filter by organization ID - shows only layer groups this org has access to
    - **group_id**: Filter by specific layer group ID - Optional
    
    **Returns:**
    ```json
    {
      "orgs": [
        {
          "org_id": 1,
          "org_name": "Org 1",
          "layer_groups": [
            {"id": 1, "group_name": "Group A", "name": "Group A"},
            {"id": 2, "group_name": "Group B", "name": "Group B"}
          ],
          "layer_group_count": 2
        }
      ]
    }
    ```
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Construct the filters object (only include non-None values)
    filters = {}
    if org_id_list is not None:
        filters["org_id_list"] = org_id_list
    if group_id is not None:
        filters["group_id"] = group_id
    
    # Create the form object
    form = OrgCentricRequest(
        user_id=user_context["user_id"],
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the org-centric handler
    return await handler_layer_group_list_org_centric(form, db)


@manage_router.post("/layers/access_org_centric", summary="Update Organization Layer Access")
async def update_org_layer_access(
    user_context: CurrentUserContext,
    form: AdminUpdateOrgLayerAccess,
    db: DBSession
):
    """
    Create access for an organization to multiple layers.
    
    Requires Kitsa admin or superadmin permissions.

    target_org_id: Organization ID to grant access to
    target_layer_ids: List of layer IDs to grant access to (minimum 1 required)

    The system will:
    - Skip public layers (no access needed)
    - Skip layers that already have access
    - Only create access for private layers that don't have access yet
    - Validate that all layer IDs exist in the system
    - Will delete existing access for layers not in the target list

    Returns detailed information about which layers were processed in each category.
    """
    form.user_id = user_context["user_id"]
    return await handler_org_layer_access(form, db)

@manage_router.post("/layers/access_layer_centric",summary="Update Layer Access for Multiple Organizations")
async def update_layer_org_access(
    user_context: CurrentUserContext,
    form: AdminUpdateLayerOrgAccess,
    db: DBSession
):
    """
     Update organization access for a specific layer - requires Kitsa Admin or higher
    
    - **target_layer_id**: Single layer ID to update access for (required)
    - **target_org_ids**: List of organization IDs that should have access to this layer (minimum 1 required)
    
    The system will synchronize access by:
    - Creating access for organizations in target_org_ids that don't have access
    - Removing access for organizations not in target_org_ids that currently have access
    - Validating that the layer and all organization IDs exist in the system
    
    Returns detailed information about which organizations were processed in each category.
    """
    form.user_id = user_context["user_id"]
    return await handler_layer_org_access(form, db)

@manage_router.get("/layers/get_org_layers/{org_id}", summary="Get all private layer groups for specific organization (admin only)")
async def admin_get_org_layers(
    user_context: CurrentUserContext,
    db: DBSession,
    org_id: int = Path(..., description="Organization ID to get layers for"),
    # Pagination parameters
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)")
):
    """
    Get all private layer groups with access status for a specific organization - requires Kitsa Admin or higher
    
    **Single Organization View**: Returns all private layer groups with `is_added` flag indicating if the organization has access.
    This is designed for the organization management UI where you want to see/update which layer groups an organization can access.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns only private layer groups (public layer groups don't need access management)
    
    **Parameters:**
    - **org_id**: Organization ID to check layer access for (required)
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, layer_id, is_public) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    
    **Returns:**
    ```json
    {
      "layer_groups": [
        {
          "id": 1,
          "group_name": "Group A",
          "name": "Group A",
          "is_added": true
        },
        {
          "id": 2,
          "group_name": "Group B",
          "name": "Group B",
          "is_added": false
        }
      ],
      "layer_group_count": 2
    }
    ```
    
    **Use Case:**
    Perfect for organization management UI where you click on an organization and want to see all private layer groups 
    with checkboxes indicating which ones the org currently has access to.
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Create the form object
    form = SingleOrgRequest(
        user_id=user_context["user_id"],
        org_id=org_id,
        pagination=pagination
    )
    
    # Call the single org handler
    return await handler_layer_group_list_single_org(form, db)


## Manage Prescreening routes
@manage_router.get('/prescreening/list', summary='List and filter prescreenings with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    org_id: Optional[int] = Query(None, description="Organization ID"),
    status: Optional[List[str]] = Query(default=None, description="Status filter (draft, in_progress, in_review, approved, finalized, archived)"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    trial_name: Optional[str] = Query(None, description="Trial name/title search (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):
    """
    List and filter prescreenings with comprehensive filtering options and pagination.
    
    **Filters available:**
    - **org_id**: Filter by Organization
    - **Status**: Filter by prescreening status (draft, in_progress, in_review, approved, finalized, archived)
    - **Tags**: Filter by prescreening tags (send multiple times: tags=high-priority&tags=urgent)
    - **Notes**: Search in prescreening notes (partial match)
    - **Trial Name**: Search by trial title or trial ID (partial match)
    
    **Returns:**
    - List of prescreenings matching the filters
    - Pagination metadata (total count, current page, etc.)
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreenings retrieved successfully",
            "data": {
                "prescreenings": [
                    {
                        "id": 123,
                        "pre_screening_uq_id": "KSM-A1B2C3D4",
                        "trial_id": "NCT05966480",
                        "protocol_version_name": "v1.2",
                        "status": "in_progress",
                        "trial_title": "Phase III Study of Drug X",
                        "conditions": ["Diabetes", "Hypertension"],
                        "sponsors": ["Pharma Corp"],
                    }
                ],
                "pagination": {
                    "total_count": 45,
                    "page": 0,
                    "limit": 25,
                    "total_pages": 2
                }
            }
        }
    ```
    """
    
    # Handle array notation from query params (status[], tags[])
    query_params = dict(request.query_params)
    
    # Process status with array notation
    if 'status[]' in query_params and not status:
        status_values = request.query_params.getlist('status[]')
        status = status_values if status_values else None
    
    # Process tags with array notation
    if 'tags[]' in query_params and not tags:
        tags_values = request.query_params.getlist('tags[]')
        tags = tags_values if tags_values else None
    
    # Create the form object with the request parameters
    form = GetPrescreeningsForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        status=status,
        tags=tags,
        notes=notes,
        trial_name=trial_name,
        page=page,
        limit=limit,
    )
    
    return await list_prescreening_handler(form, db)


@manage_router.patch('/prescreening/{prescreening_id}/update', summary='Update prescreening status, notes, or tags')
async def update_prescreening(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdatePreScreeningForm,
    prescreening_id: int = Path(..., description="PK"),
):
    """
    Update prescreening status, notes, and/or tags.
    
    **Path Parameters:**
    - **prescreening_id**: PK of prescreening
    
    **Request Body (all fields optional, at least one required):**
    ```json
        {
            "status": "in_progress",
            "notes": "Updated notes for this prescreening",
            "tags": ["high-priority", "diabetes"]
        }
    ```

    **Returns:**
    - Updated prescreening information
    - List of fields that were updated
    
    **Example Response:**
    ```json
        {
            "status": "success",
            "message": "Prescreening updated successfully. Updated fields: status, notes, tags",
            "data": {
                "id": 123,
                "pre_screening_uq_id": "KSM-A1B2C3D4",
                "trial_id": "NCT06354660",
                "protocol_version_name": "v1.2",
                "status": "in_progress",
                "notes": "Updated notes for this prescreening",
                "tags": ["high-priority", "diabetes"],
                "updated_fields": ["status", "notes", "tags"]
            }
        }
    ```
    """
    
    form.prescreening_id = prescreening_id
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.is_admin = True

    return await update_prescreening_handler(form, db)


@manage_router.post('/prescreening/delete', summary='Delete or archive multiple prescreenings')
async def delete_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: DeletePreScreeningForm,
):
    """
    Delete or archive multiple prescreenings in a batch operation.
    
    **Request Body:**
    ```json
        {
            "prescreening_id_list": [1, 2],
            "permanently_delete": false
        }
    ```
    
    **Parameters:**
    - **prescreening_id_list**: Array of trial IDs to delete/archive (required, minimum 1)
    - **permanently_delete**: Boolean flag for deletion behavior
      - `false` (default): Archive prescreenings (set status to 'archived')
      - `true`: Permanently delete prescreenings and all related data
    
    **Returns:**
    - **processed**: List of successfully processed prescreenings with action taken
    - **not_found**: List of trial IDs that were not found
    - **errors**: List of trial IDs that encountered errors during processing
    - **summary**: Aggregate statistics of the operation
    
    **Example Response (Permanent Delete Mode):**
    ```json
        {
            "status": "success",
            "message": "Successfully permanently deleted 1 prescreening(s). 1 not found.",
            "data": {
                "processed": [
                    {
                        "prescreening_id": 1,
                        "action": "deleted",
                        "pre_screening_uq_id": "KSM-A1B2C3D4"
                    }
                ],
                "not_found": [100],
                "errors": [],
                "summary": {
                    "total_requested": 2,
                    "successfully_processed": 1,
                    "not_found": 1,
                    "errors": 0,
                    "action": "permanent_deletion"
                }
            }
        }
    ```
    """
    
    form.org_id = user_context['active_org_id']
    form.user_id = user_context['user_id']
    form.is_admin = True

    return await delete_prescreening_handler(form, db)


# Manage IE routes
@manage_router.get('/criteria/list', summary='List and filter IE with pagination')
async def list_prescreenings(
    db: DBSession,
    user_context: KitsaAdminContext,
    request: Request,
    trial_id: Optional[str] = Query(None, description="Trial ID"),
    version_name: Optional[str] = Query(None, description="Version Name"),
    split_yn: Optional[bool] = Query(False, description="Split yes or not"),
    query_mapped_yn: Optional[bool] = Query(False, description="Query mapped yes or not"),
    tags: Optional[List[str]] = Query(default=None, description="Tags filter"),
    notes: Optional[str] = Query(None, description="Notes search text (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(25, gt=0, le=100, description="Max number of results per page"),
):  
    # Handle array notation from query params (status[], tags[])
    query_params = dict(request.query_params)

    # Process tags with array notation
    if 'tags[]' in query_params and not tags:
        tags_values = request.query_params.getlist('tags[]')
        tags = tags_values if tags_values else None
    
    # Create the form object with the request parameters
    form = KitsaAdminIEDashboardForm(
        trial_id=trial_id,
        version_name=version_name,
        split_yn=split_yn,
        query_mapped_yn=query_mapped_yn,
        tags=tags,
        notes=notes,
        page=page,
        limit=limit,
    )
    
    return await handler_ie_dashboard(form, db)


@manage_router.post('/criteria/create', summary='Create a new IESource version')
async def create_ie_source(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: CreateIESourceForm,
):
    """
    Create a new IESource (Inclusion/Exclusion criteria source) version.
    
    This endpoint creates a new version of eligibility criteria for a trial.
    The version_id will be auto-incremented based on existing versions for the trial_id.
    
    **Key Points:**
    - Uses trial_id (NCT ID) and version_id as natural key
    - Leave version_id as null to create a new version
    - Stores eligibility criteria and basic demographic criteria
    - Does NOT create prescreening records (use prescreening endpoints for that)
    
    **Request Body:**
    ```json
    {
        "trial_id": "NCT00001159",
        "version_id": null,
        "version_name": "Protocol v1.2",
        "trial_display_name": "Drug X Diabetes Study",
        "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
        "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
        "sponsors": [
            {
                "name": "Pharma Corporation",
                "agency_class": "industry",
                "lead_or_collaborator": "lead"
            }
        ],
        "eligibility_criteria": "Inclusion Criteria:\\n- Age 18-65\\n- Diagnosed with Type 2 Diabetes\\n\\nExclusion Criteria:\\n- Pregnant or nursing",
        "basic_criteria": [
            {
                "criteria_id": 1,
                "criteria_type": "minimum_age",
                "criteria_text": "18"
            },
            {
                "criteria_id": 2,
                "criteria_type": "maximum_age",
                "criteria_text": "65"
            },
            {
                "criteria_id": 3,
                "criteria_type": "gender",
                "criteria_text": "All"
            }
        ],
        "tags": ["diabetes", "phase-3"],
        "notes": "New IE source for Q1 2025"
    }
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource created successfully for trial NCT00001159 version 1",
        "data": {
            "ie_source": {
                "id": 456,
                "trial_id": "NCT00001159",
                "version_id": 1,
                "version_name": "Protocol v1.2",
                "gender": "ALL",
                "minimum_age": "18",
                "maximum_age": "65",
                "tags": ["diabetes", "phase-3"],
                "notes": "New IE source for Q1 2025"
            },
            "trial_info": {
                "trial_title": "Phase III Study of Drug X in Type 2 Diabetes",
                "trial_display_name": "Drug X Diabetes Study",
                "conditions": ["Type 2 Diabetes", "Hyperglycemia"],
                "sponsors": [...]
            },
            "operation": "created",
            "version_id": 1
        }
    }
    ```
    
    **Notes:**
    - trial_info (title, conditions, sponsors) is returned for reference but NOT stored in IESource
    - These should be stored separately in prescreening tables if needed
    - version_id will be auto-incremented (1, 2, 3, ...) per trial_id
    """
    
    form.user_id = user_context['user_id']

    return await handler_criteria_create(form, db)


@manage_router.patch('/criteria/{trial_id}/{version_id}/update', summary='Update an existing IESource version')
async def update_ie_source(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdateIESourceForm,
    trial_id: str = Path(..., description="Trial identifier (NCT ID, e.g., NCT00001159)"),
    version_id: int = Path(..., description="Version ID"),
):
    """
    Update an existing IESource (Inclusion/Exclusion criteria source) version.
    
    This endpoint updates eligibility criteria for a specific trial_id and version_id.
    
    **Key Points:**
    - Uses trial_id (NCT ID) and version_id as natural key
    - version_id MUST be provided in request body
    - Updates the existing IESource record
    - Does NOT create prescreening records
    
    **Request Body:**
    ```json
    {
        "trial_id": "NCT00001159",
        "version_id": 1,
        "version_name": "Protocol v1.3 - Updated",
        "trial_title": "Phase III Study of Drug X in Type 2 Diabetes - Updated",
        "conditions": ["Type 2 Diabetes", "Hyperglycemia", "Obesity"],
        "sponsors": [
            {
                "name": "Pharma Corporation",
                "agency_class": "industry",
                "lead_or_collaborator": "lead"
            }
        ],
        "eligibility_criteria": "Updated eligibility criteria text",
        "basic_criteria": [
            {
                "criteria_id": 1,
                "criteria_type": "minimum_age",
                "criteria_text": "21"
            },
            {
                "criteria_id": 2,
                "criteria_type": "maximum_age",
                "criteria_text": "70"
            },
            {
                "criteria_id": 3,
                "criteria_type": "gender",
                "criteria_text": "All"
            }
        ],
        "tags": ["diabetes", "phase-3", "updated"],
        "notes": "Updated IE source"
    }
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource updated successfully for trial NCT00001159 version 1",
        "data": {
            "ie_source": {
                "id": 456,
                "trial_id": "NCT00001159",
                "version_id": 1,
                "version_name": "Protocol v1.3 - Updated",
                "gender": "ALL",
                "minimum_age": "21",
                "maximum_age": "70",
                "tags": ["diabetes", "phase-3", "updated"],
                "notes": "Updated IE source"
            },
            "trial_info": {...},
            "operation": "updated",
            "version_id": 1
        }
    }
    ```
    
    **Error Responses:**
    - 404: IESource not found for the given trial_id and version_id
    """
    form.trial_id = trial_id
    form.version_id = version_id
    form.user_id = user_context['user_id']

    if form.version_id is None:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=400,
            detail="version_id is required for updates. Use POST /create to create a new version."
        )
    
    return await handler_criteria_update(form, db)


@manage_router.get('/criteria/{trial_id}/{version_id}/details', summary='Get IESource details by trial_id and version_id')
async def get_ie_source_details(
    db: DBSession,
    user_context: CurrentUserContext,
    trial_id: str = Path(..., description="Trial identifier (NCT ID, e.g., NCT00001159)"),
    version_id: int = Path(..., description="Version ID"),
):
    """
    Get complete IESource (Inclusion/Exclusion criteria source) details.
    
    Retrieves eligibility criteria and all associated information for a specific
    trial_id and version_id combination.
    
    **Path Parameters:**
    - **trial_id**: NCT ID (e.g., "NCT00001159")
    - **version_id**: Version number (e.g., 1, 2, 3)
    
    **Example Request:**
    ```
    GET /kitsa-admin/criteria/NCT00001159/1/details
    ```
    
    **Response:**
    ```json
    {
        "status": "success",
        "message": "IESource details retrieved successfully for trial NCT00001159 version 1",
        "data": {
            "id": 456,
            "trial_id": "NCT00001159",
            "version_id": 1,
            "version_name": "Protocol v1.2",
            "eligibility_criteria": "Inclusion Criteria:\\n- Age 18-65\\n...",
            "basic_criteria": [
                {
                    "criteria_id": 1,
                    "criteria_type": "minimum_age",
                    "criteria_text": "18"
                },
                {
                    "criteria_id": 2,
                    "criteria_type": "maximum_age",
                    "criteria_text": "65"
                },
                {
                    "criteria_id": 3,
                    "criteria_type": "gender",
                    "criteria_text": "ALL"
                }
            ],
            "tags": ["diabetes", "phase-3"],
            "notes": "IE source notes",
            "source": null,
            "split_yn": false,
            "query_mapped_yn": false,
            "query_registered_yn": false,
            "query_dnf_yn": false,
            "criteria_final_yn": false,
            "interim_yn": false,
            "status": {},
            "gender": "ALL",
            "minimum_age": "18",
            "maximum_age": "65",
            "healthy_volunteers": null,
            "population": null,
            "gender_description": null,
            "gender_based": null,
            "adult": null,
            "child": null,
            "older_adult": null
        }
    }
    ```
    
    **Use Cases:**
    - Viewing eligibility criteria before creating a prescreening
    - Checking version information
    - Reviewing basic demographic criteria
    - Verifying IE processing status (split_yn, query_mapped_yn, etc.)
    
    **Error Responses:**
    - 404: IESource not found for the given trial_id and version_id
    """
    
    form = GetIESourceDetailsForm(
        user_id=user_context["user_id"],
        trial_id=trial_id,
        version_id=version_id
    )
    
    return await handler_criteria_details(form, db)


@manage_router.patch(
    '/criteria/{trial_id}/{version_id}/org',
    summary='Update organization assignments for an IESource'
)
async def update_ie_source_organizations(
    db: DBSession,
    user_context: KitsaAdminContext,
    form: UpdateOrganizationsForm,
    trial_id: str = Path(..., description="Trial identifier (NCT ID)"),
    version_id: int = Path(..., description="Version ID of the IESource"),
):
    """
    Update organization assignments for an IESource by syncing to the desired state.
    
    This endpoint compares the input org_ids with current assignments and automatically:
    - **Adds** new organizations (creates MyPreScreening records)
    - **Removes** unassigned organizations (archives or deletes based on permanently_delete flag)
    - **Reactivates** archived organizations if they're in the input
    - **Keeps** existing active assignments unchanged

    **Path Parameters:**
    - **trial_id**: Trial identifier (e.g., NCT05966480)
    - **version_id**: Version ID of the IESource
    
    **Request Body:**
    ```json
    {
        "org_ids": [881, 882, 883],
        "permanently_delete": false
    }
    ```
    
    **Parameters:**
    - **org_ids**: List of organization IDs that should be assigned (can be empty to remove all)
    - **permanently_delete**: Boolean flag for handling removed organizations
      - `false` (default): Archive prescreenings for orgs not in the list (can be reactivated later)
      - `true`: Permanently delete prescreenings for orgs not in the list (cannot be recovered)
    
    **Process Flow:**
    1. Get current organization assignments for this IESource
    2. Compare with input org_ids to determine:
       - Organizations to add (in input but not in current)
       - Organizations to remove (in current but not in input)
       - Organizations to keep (in both)
    3. Execute changes:
       - Create MyPreScreening + PreScreeningTrialInfo for new organizations
       - Copy IESplit records from existing prescreenings
       - Reactivate archived prescreenings if they're in the input
       - Archive or delete removed organizations based on flag
    
    **Examples:**
    
    **Example 1: Initial Assignment**
    ```
    Current: []
    Input: [881, 882, 883]
    Result: Creates 3 new prescreenings
    ```
    
    **Example 2: Adding Organizations**
    ```
    Current: [881, 882]
    Input: [881, 882, 883, 884]
    Result: Keeps 881, 882 unchanged; Creates 883, 884
    ```
    
    **Example 3: Removing Organizations (Archive)**
    ```
    Current: [881, 882, 883]
    Input: [881, 882]
    permanently_delete: false
    Result: Keeps 881, 882 unchanged; Archives 883
    ```
    
    **Example 4: Removing Organizations (Permanent)**
    ```
    Current: [881, 882, 883]
    Input: [881]
    permanently_delete: true
    Result: Keeps 881 unchanged; Permanently deletes 882, 883
    ```
    
    **Example 5: Reactivating Archived**
    ```
    Current: [881 (active), 882 (archived)]
    Input: [881, 882]
    Result: Keeps 881 unchanged; Reactivates 882 to DRAFT
    ```
    
    **Example 6: Remove All**
    ```
    Current: [881, 882, 883]
    Input: []
    permanently_delete: false
    Result: Archives all 3 organizations
    ```
    
    **Returns:**
    - Details of all changes made
    - Summary statistics
    
    **Example Response:**
    ```json
    {
        "status": "success",
        "message": "Added 2 new organization(s). Archived 1 organization(s). 2 organization(s) unchanged.",
        "data": {
            "ie_source": {
                "id": 123,
                "trial_id": "NCT05966480",
                "version_id": 1,
                "version_name": "v1.0"
            },
            "created": [
                {
                    "org_id": 884,
                    "pre_screening_uq_id": "KSM-A1B2C3D4",
                    "id": 457,
                    "copied_ie_splits": 15
                }
            ],
            "reactivated": [],
            "unchanged": [
                {
                    "org_id": 881,
                    "pre_screening_uq_id": "KSM-E5F6G7H8",
                    "id": 455,
                    "status": "in_progress"
                }
            ],
            "archived": [
                {
                    "org_id": 882,
                    "pre_screening_uq_id": "KSM-I9J0K1L2",
                    "id": 456
                }
            ],
            "deleted": [],
            "summary": {
                "input_org_count": 3,
                "added": 1,
                "reactivated": 0,
                "unchanged": 2,
                "archived": 1,
                "deleted": 0,
                "action": "archiving"
            }
        }
    }
    ```
    
    **Warning:**
    Permanent deletion will cascade to all related records including:
    - PreScreeningTrialInfo
    - PreScreeningEligibilitiesWeight
    - SmartMatch records and all related smart match tables
    - All volunteer-specific data
    
    Use with caution - archived prescreenings can be reactivated, but deleted ones cannot be recovered.
    """
    
    # Override form values with path parameters and user context
    form.trial_id = trial_id
    form.version_id = version_id
    form.user_id = user_context['user_id']
    
    return await handler_assign_criteria_to_org(form, db)


@manage_router.delete('/criteria/{trial_id}/{version_id}/delete', summary='Delete IESource by trial_id and version_id')
async def delete_ie_source(
    db: DBSession,
    user_context: CurrentUserContext,
    trial_id: str = Path(..., description="Trial identifier (NCT ID, e.g., NCT00001159)"),
    version_id: int = Path(..., description="Version ID"),
    force: Optional[bool] = Query(False, description="Safe mode indicator"),
):
    """
    Delete an IESource (Inclusion/Exclusion criteria source) by trial_id and version_id.
    
    **⚠️ CASCADE WARNING:**
    
    If MyPreScreening records reference this IESource (via trial_id_ie_source FK), 
    deleting the IESource will CASCADE DELETE all those prescreenings and ALL their related data:
    - MyPreScreening records (potentially across multiple organizations)
    - PreScreeningTrialInfo
    - SmartMatch records
    - SmartMatchDetails
    - SmartMatchStatus
    - SmartMatchFacility
    - LlmResults
    - InterimLocalCode
    - InterimGlobalCode
    - TrialVolunteerDetails
    - IESplit records
    - IEQueryMapping records
    - IEInterimGlobalCode
    - IEInterimLocalCode
    
    **Safety Mechanism:**
    
    This endpoint provides two modes:
    
    1. **Safe Mode (force=false, default):**
       - Checks if any MyPreScreening records reference this IESource
       - If references exist, returns 409 Conflict error
       - Prevents accidental data loss
       - Recommended for normal use
    
    2. **Force Mode (force=true):**
       - Allows deletion even if prescreenings reference this IESource
       - Cascade deletes ALL dependent records
       - **DESTRUCTIVE** - use with extreme caution!
       - Only use when you're certain you want to delete everything
    
    
    **Example Response (Safe Mode - Prevented):**
    ```json
    {
        "status": "error",
        "detail": "Cannot delete IESource: 3 prescreening(s) reference this IESource. Deleting will cascade delete all prescreenings and their related data (smart match, etc.). Set force=true to explicitly allow cascade deletion."
    }
    ```
    
    **Example Response (Safe Mode - Success):**
    ```json
    {
        "status": "success",
        "message": "Successfully deleted IESource for trial NCT00001159 version 1",
        "data": {
            "deleted_ie_source": {
                "trial_id": "NCT00001159",
                "version_id": 1,
                "id": 456
            },
            "cascade_info": {
                "prescreenings_deleted": 0,
                "cascade_occurred": false
            }
        }
    }
    ```
    
    **Example Response (Force Mode - Cascade Delete):**
    ```json
    {
        "status": "success",
        "message": "Successfully deleted IESource for trial NCT00001159 version 1 (cascade deleted 3 prescreening(s))",
        "data": {
            "deleted_ie_source": {
                "trial_id": "NCT00001159",
                "version_id": 1,
                "id": 456
            },
            "cascade_info": {
                "prescreenings_deleted": 3,
                "cascade_occurred": true
            }
        }
    }
    ```
    """
    form = DeleteIESourceForm(
        user_id = user_context['user_id'],
        trial_id=trial_id,
        version_id=version_id,
        force=force
    )
    
    return await handler_criteria_delete(form, db)


@manage_router.get('/ie/{trial_id}/{version_id}/split/details', description="Retrieve the split details for the given criteria")
async def get_ie_split_details(
    db      : DBSession,
    user_context: KitsaAdminContext,
    trial_id: str = Path(..., description="Filter by name (partial match)"),
    version_id: int = Path(..., description="Filter by status (new_request, in_review, approved, rejected)"),
):
    form = KitsaAdminIESplitDetailForm(
        user_id = user_context['user_id'],
        trial_id = trial_id,
        version_id = version_id,
    )
    return await handler_ie_split_details(form, db)


@manage_router.post('/ie/{trial_id}/{version_id}/split/generate', description="Generate the split for the given criteria")
async def generate_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: IESplitGenerateRequestForm,
    trial_id: str = Path(..., description="Filter by name (partial match)"),
    version_id: int = Path(..., description="Filter by status (new_request, in_review, approved, rejected)"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id
    form.version_id = version_id

    return await handler_ie_split_generate(form, db)


@manage_router.patch('/ie/{trial_id}/split/edit', description="Edit the IE split")
async def edit_ie_split(
    db      : DBSession,
    user_context: KitsaAdminContext,
    form: CriteriaSplitEditForm,
    trial_id: str = Path(..., description="Filter by name (partial match)"),
):
    form.user_id = user_context['user_id']
    form.trial_id = trial_id

    return await handler_ie_split_update(form, db)


@manage_router.websocket('/ie/{trial_id}/ws')
async def send_message(
    trial_id: str,
    websocket: WebSocket,
    db: DBSession,
    kitsa_access_token: Optional[str] = Cookie(None),
):
    """Send a message - MODERNIZED with simplified parameters"""
    connection_id = uuid.uuid4().hex
    
    try:
        # Connect the WebSocket
        await websocket_manager.connect(websocket, connection_id)

        if not kitsa_access_token:
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='expired')
            )
            websocket_manager.disconnect(connection_id)
            return

        current_user = decode_token(kitsa_access_token)

        if not current_user or not current_user.get('sub'):
            await websocket_manager.send_message(
                connection_id,
                Message(type='error', message='expired')
            )
            websocket_manager.disconnect(connection_id)
            return

        # Listen for messages
        while True:
            # Receive message from client
            client_message = json.loads(await websocket.receive_text())

            if not isinstance(client_message.get('action'), int):
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Invalid action: {client_message.get('action')}"
                    )
                )
                continue

            action = client_message['action']
            version_id = client_message.get('version_id')

            if action == 'split':
                if not version_id or not isinstance(version_id, int):
                    await websocket_manager.send_message(
                        connection_id,
                        Message(
                            type='error',
                            message=f"invalid version_id: {version_id}"
                        )
                    )

                if not client_message.get('source_criteria'):
                    await websocket_manager.send_message(
                        connection_id,
                        Message(
                            type='error',
                            message="source_criteria is required for split action"
                        )
                    )

                form = IESplitGenerateRequestForm(
                    user_id=current_user['sub'],
                    trial_id=trial_id,
                    version_id=version_id,
                    source_criteria=client_message['source_criteria'],
                    confirm=True
                )

                # Process the message (this creates a background task)
                asyncio.create_task(handler_send_split_ws_message(form, db, connection_id))
            else:
                await websocket_manager.send_message(
                    connection_id,
                    Message(
                        type='error',
                        message=f"Invalid action: {client_message.get('action')}"
                    )
                )
                continue

    except WebSocketDisconnect:
        websocket_manager.disconnect(connection_id)
        print(f"Client {connection_id} disconnected")
        
    except Exception as e:
        print(f"Unexpected error in WebSocket connection {connection_id}: {e}")
        websocket_manager.disconnect(connection_id)
        await websocket.close()
