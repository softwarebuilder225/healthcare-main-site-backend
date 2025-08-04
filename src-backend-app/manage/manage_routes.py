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
