from fastapi import APIRouter, Query, Depends
from typing import Dict, Any, List, Optional, Annotated


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_current_user_id, get_optional_user_active_org_id


# Import handlers
from manage.claim_site.handler_manage_claim_site_add import handler as add_claim_site_handler, AddClaimSiteForm
from manage.claim_site.handler_manage_claim_site_list import handler as list_claim_sites_handler, ListClaimSiteForm
from manage.claim_site.handler_manage_claim_site_delete import handler as delete_claim_site_handler, DeleteClaimSiteForm
from manage.claim_site.handler_manage_claim_site_update import handler as update_claim_site_handler, UpdateClaimSiteForm
from manage.claim_site.handler_manage_claim_site_approve import handler as approve_claim_site_handler, ApproveClaimSiteForm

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
    db: DBSession,
    user_id: UserID
):
    """Create a new claim site request"""
    return await add_claim_site_handler(claim_site_data, db, user_id)


@manage_router.get("/claim-site/list")
async def get_claim_sites(
    db      : DBSession,
    name    : str = Query(None, description="Name of the claim site"),
    page    : int = Query(0, description="Page number (0-based)"),
    limit   : int = Query(20, description="Max number of results"),
    sort_by : str = Query("created_at", description="Sort field"),
    sort_dir: str = Query("desc", description="Sort direction (asc/desc)")
):
    """
    Get claim sites for an organization with optional filtering
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name)
    - **sort_dir**: Sort direction (asc/desc)
    """
    
    # Create the form object with the request parameters
    form = ListClaimSiteForm(
        name=name,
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
    - **name**: Optional name to update
    - **contact_email**: Optional contact email to update
    - **contact_phone**: Optional contact phone to update
    - **role**: Optional role to update
    - **comment**: Optional comment to update
    - **status**: Optional status to update
    - **tags**: Optional tags to update
    - **notes**: Optional notes to update
    """
    update_data.claim_site_id = claim_site_id
    
    return await update_claim_site_handler(update_data, db)


@manage_router.put("/claim-site/approve/{claim_site_id}")
async def approve_claim_site(
    update_data: ApproveClaimSiteForm,
    claim_site_id: int,
    db: DBSession
):
    """
    Approve claim site
    
    - **claim_site_id**: Claim site ID to approve
    """
    update_data.claim_site_id = claim_site_id
    
    return await approve_claim_site_handler(update_data, db)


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
