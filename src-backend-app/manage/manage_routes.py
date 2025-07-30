from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional, Annotated


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id


from manage.register_site.handler_manage_register_site_list     import handler as handler_manage_register_site_list, SiteRegistrationListFiltersForm
from manage.register_site.handler_manage_register_site_approve  import (
    approve_handler as handler_manage_register_site_approve,
    reject_handler as handler_manage_register_site_reject
)
from manage.register_site.forms import SiteRegistrationApproveForm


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
    db: DBSession,
    user_id: UserID,
    form: SiteRegistrationApproveForm,
):
    """
    Approve a site registration request.
    
    - **request_id**: ID of the site registration request to approve
    - **form**: Form containing approval details
    """
    return await handler_manage_register_site_approve(request_id, form.org_id, db, user_id)


@manage_router.put("/sites/registers/{request_id}/reject", summary="Reject Site Registration Request")
async def reject_site_registration(
    request_id: int,
    rejection_reason: str,
    db: DBSession,
    user_id: UserID,
    internal_notes: Optional[str] = None,
):
    """
    Reject a site registration request.
    
    - **request_id**: ID of the site registration request to reject
    - **rejection_reason**: Reason for rejection
    - **internal_notes**: Optional internal notes (not visible to requester)
    """
    return await handler_manage_register_site_reject(request_id, rejection_reason, internal_notes, db, user_id)
