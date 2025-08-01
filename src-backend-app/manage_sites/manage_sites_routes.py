from fastapi import APIRouter, Depends
from typing import Optional, Annotated

from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type

from manage_sites.handler_manage_site_list import handler as handler_manage_site_list, GetOrgSitesForm


# Create router with prefix and tag
manage_sites_router = APIRouter()

UserID = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


@manage_sites_router.get("/list", summary="Get Sites managed by the active organization")
async def get_site_registration_requests(
    user_id             : UserID,
    active_org_id       : ActiveOrgId,
    active_org_type     : ActiveOrgType,
    db                  : DBSession,
    filters: GetOrgSitesForm = Depends(GetOrgSitesForm)
):
    """
    Get a paginated list of site registration requests with filtering options.
    
    - **filters**: Query parameters for filtering, pagination, and sorting
    """
    filters.org_id = active_org_id
    filters.org_type = active_org_type
    filters.user_id = user_id
    return await handler_manage_site_list(filters, db)
