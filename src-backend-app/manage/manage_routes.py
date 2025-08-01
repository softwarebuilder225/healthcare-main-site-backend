from fastapi import APIRouter, Depends
from typing import Optional, Annotated

from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id

from manage.register_site.handler_manage_register_site_list     import handler as handler_manage_register_site_list, SiteRegistrationListFiltersForm
from manage.register_site.handler_manage_register_site_approve  import (
    approve_handler as handler_manage_register_site_approve, SiteRegistrationApproveForm,
    reject_handler as handler_manage_register_site_reject, SiteRegistrationRejectForm
)


# Create router with prefix and tag
manage_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]


@manage_router.get("/sites/registers", summary="Get Site Registration Requests")
async def get_site_registration_requests(
    user_id: UserID,
    db: DBSession,
    filters: SiteRegistrationListFiltersForm = Depends(SiteRegistrationListFiltersForm)
):
    """
    Get a paginated list of site registration requests with filtering options.
    
    - **filters**: Query parameters for filtering, pagination, and sorting
    """
    return await handler_manage_register_site_list(filters, db)


@manage_router.put("/sites/registers/{request_id}/approve", summary="Approve Site Registration Request")
async def approve_site_registration(
    request_id: int,
    form: SiteRegistrationApproveForm,
    db: DBSession,
    user_id: UserID,
):
    """
    Approve a site registration request.
    
    - **request_id**: ID of the site registration request to approve
    - **form**: Form containing approval details
    """
    form.user_id = user_id
    form.request_id = request_id

    return await handler_manage_register_site_approve(request_id, form.org_id, db, user_id)


@manage_router.put("/sites/registers/{request_id}/reject", summary="Reject Site Registration Request")
async def reject_site_registration(
    request_id: int,
    form: SiteRegistrationRejectForm,
    db: DBSession,
    user_id: UserID
):
    """
    Reject a site registration request.
    
    - **request_id**: ID of the site registration request to reject
    - **form**: Form containing rejection details
    - **db**: Database session
    - **user_id**: ID of the user rejecting the request
    """
    form.user_id = user_id
    form.request_id = request_id

    return await handler_manage_register_site_reject(form, db)
