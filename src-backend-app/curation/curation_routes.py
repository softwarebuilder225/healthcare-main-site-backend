from fastapi import APIRouter, Path, Query, Depends
from typing import Optional, List, Annotated

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

# Import handlers

#--------------------------
# Site Deletion handlers
#--------------------------
from curation.delete.handler_submit_delete_sites    import handler as handler_submit_delete_sites, SubmitDeleteSitesForm
from curation.delete.handler_approve_delete_sites   import handler as handler_approve_delete_sites, ApproveDeleteSitesForm
from curation.delete.handler_no_approve_delete_sites import handler as handler_no_approve_delete_sites, NoApproveDeleteSitesForm


from curation.rename.handler_rename_sites           import handler as handler_rename_site, RenameSiteForm
from curation.merge.handler_merge_sites             import handler as handler_merge_sites, MergeSitesForm
from curation.list_master.handler_list_master_sites import handler as handler_list_masters, ListMastersForm

# from curation.laton.handler_update_location import handler as handler_update_location, UpdateLocationForm
# from curation.relocate.handler_relocate_site import handler as handler_relocate_site, RelocateSiteForm
# from curation.restore.handler_restore_site import handler as handler_restore_site, RestoreSiteForm
# from curation.history.handler_site_history import handler as handler_site_history, SiteHistoryForm
# from curation.list_deleted.handler_deleted_sites import handler as handler_deleted_sites, DeletedSitesForm

# Create router with prefix and tag
curation_router = APIRouter()

# Type alias for authenticated user
UserID = Annotated[int, Depends(get_current_user_id)]


#--------------------------
# Site Deletion
#--------------------------

@curation_router.post("/sites/submit-deletion", summary="Submit Sites for Deletion Review")
async def submit_sites_for_deletion(
    form_data: SubmitDeleteSitesForm,
    user_id: UserID,
    db: DBSession
):
    """
    Submit multiple sites for deletion review. This creates pending deletion records
    that need to be approved before the sites are actually deleted.
    
    - **site_ids**: List of database IDs of sites to submit for deletion
    - **reason**: Explanation for why the sites should be deleted
    """
    form_data.user_id = user_id
    return await handler_submit_delete_sites(form_data, db)


@curation_router.post("/sites/approve-deletion", summary="Approve Pending Site Deletions")
async def approve_site_deletions(
    form_data: ApproveDeleteSitesForm,
    user_id: UserID,
    db: DBSession
):
    """
    Approve pending site deletions. This will actually delete the sites from the
    main sites table and update their visibility status.
    
    - **kitsa_ids**: List of Kitsa IDs (e.g., KS-XXXXXXXX) to approve for deletion
    """
    form_data.user_id = user_id
    return await handler_approve_delete_sites(form_data, db)


@curation_router.post("/sites/delete-immediate", summary="Delete Sites Immediately (No Approval)")
async def delete_sites_immediate(
    form_data: NoApproveDeleteSitesForm,
    user_id: UserID,
    db: DBSession
):
    """
    Delete multiple sites immediately without approval workflow.
    ⚠️ **ADMIN ONLY** - This bypasses the approval process and deletes sites immediately.
    
    - **site_ids**: List of database IDs of sites to delete immediately
    - **reason**: Explanation for why the sites are being deleted
    """
    form_data.user_id = user_id
    return await handler_no_approve_delete_sites(form_data, db)


# Delete Site (Legacy - now redirects to submit)
@curation_router.delete("/sites/{site_id}", summary="Delete a Site (Legacy)")
async def delete_site(
    user_id: UserID,
    db: DBSession,
    site_id: int = Path(..., description="ID of the site to delete"),
    reason: str = Query(..., description="Reason for deletion")
):
    """
    Legacy endpoint for single site deletion. This now submits the site for deletion review.
    Use the bulk endpoints for better performance.
    
    - **site_id**: The database ID of the site to delete
    - **reason**: Explanation for why the site is being deleted
    """
    form = SubmitDeleteSitesForm(
        site_ids=[site_id],
        reason=reason,
        user_id=user_id
    )
    return await handler_submit_delete_sites(form, db)


#--------------------------
# Site Renaming
#--------------------------

@curation_router.put("/sites/{site_id}/rename", summary="Rename a Site")
async def rename_site(
    user_id: UserID,
    db: DBSession,
    site_id: int = Path(..., description="ID of the site to rename"),
    new_name: str = Query(..., description="New name for the site"),
    reason: Optional[str] = Query("Site information updated", description="Reason for the change")
):
    """
    Rename a site and update its name history.
    
    - **site_id**: The database ID of the site to rename
    - **new_name**: The new name for the site
    - **reason**: Explanation for the name change
    """
    form = RenameSiteForm(
        site_id=site_id,
        new_name=new_name,
        reason=reason,
        user_id=user_id
    )
    return await handler_rename_site(form, db)

#--------------------------
# Site Change Location
#--------------------------

# Update Site Location
@curation_router.put("/sites/{site_id}/location", summary="Update Site Location")
async def update_site_location(
    user_id: UserID,
    db: DBSession,
    site_id: int = Path(..., description="ID of the site to update"),
    address: Optional[str] = Query(None, description="Street address"),
    city: Optional[str] = Query(None, description="City"),
    state: Optional[str] = Query(None, description="State/Province"),
    zip_code: Optional[str] = Query(None, description="ZIP/Postal code"),
    country: Optional[str] = Query(None, description="Country"),
    reason: Optional[str] = Query("Location information updated", description="Reason for the change")
):
    """
    Update site location information (address, city, state, etc).
    
    - **site_id**: The database ID of the site to update
    - **address**: New street address (optional)
    - **city**: New city (optional)
    - **state**: New state/province (optional)
    - **zip_code**: New ZIP/postal code (optional)
    - **country**: New country (optional)
    - **reason**: Explanation for the location change
    """
    form = UpdateLocationForm(
        site_id=site_id,
        address=address,
        city=city,
        state=state,
        zip_code=zip_code,
        country=country,
        reason=reason,
        user_id=user_id
    )
    return await handler_update_location(form, db)


#--------------------------
# Site Change Coordinates
#--------------------------

# Relocate Site (Update Coordinates)
@curation_router.put("/sites/{site_id}/relocate", summary="Update Site Coordinates")
async def relocate_site(
    user_id: UserID,
    db: DBSession,
    site_id: int = Path(..., description="ID of the site to relocate"),
    new_latitude: float = Query(..., ge=-90, le=90, description="New latitude"),
    new_longitude: float = Query(..., ge=-180, le=180, description="New longitude"),
    coordinate_source: Optional[str] = Query("manual", description="Source of coordinates (manual, geocoded, ctgov)"),
    reason: Optional[str] = Query("Coordinates updated", description="Reason for the change")
):
    """
    Update site geographical coordinates.
    
    - **site_id**: The database ID of the site to relocate
    - **new_latitude**: New latitude (-90 to 90)
    - **new_longitude**: New longitude (-180 to 180)
    - **coordinate_source**: How the coordinates were obtained
    - **reason**: Explanation for the coordinate change
    """
    form = RelocateSiteForm(
        site_id=site_id,
        new_latitude=new_latitude,
        new_longitude=new_longitude,
        coordinate_source=coordinate_source,
        reason=reason,
        user_id=user_id
    )
    return await handler_relocate_site(form, db)


#--------------------------
# Site Merge
#--------------------------
@curation_router.post("/sites/merge", summary="Merge Multiple Sites")
async def merge_sites(
    user_id: UserID,
    db: DBSession,
    source_site_ids: List[int] = Query(..., description="List of site IDs to merge"),
    target_site_id: int = Query(..., description="Target site ID to merge into"),
    reason: Optional[str] = Query("Duplicate sites merged", description="Reason for merging")
):
    """
    Merge multiple sites into one target site. The source sites will be deleted
    and their CTGov mappings will point to the target site.
    
    - **source_site_ids**: List of site IDs that will be merged and deleted
    - **target_site_id**: The site that will remain after merging
    - **reason**: Explanation for the merge
    """
    form = MergeSitesForm(
        source_site_ids=source_site_ids,
        target_site_id=target_site_id,
        reason=reason,
        user_id=user_id
    )
    return await handler_merge_sites(form, db)





# Get Pending Changes
@curation_router.get("/pending-changes", summary="Get Pending Changes")
async def get_pending_changes(
    db: DBSession,
    change_type: Optional[str] = Query(None, description="Filter by change type (name, location, coordinates, visibility, merge)"),
    page: int = Query(0, ge=0, description="Page number (0-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Number of results per page")
):
    """
    Get all pending changes that need approval.
    
    - **change_type**: Filter by specific type of change
    - **page/limit**: Pagination controls
    """
    form = PendingChangesForm(
        change_type=change_type,
        page=page,
        limit=limit
    )
    return await handler_pending_changes(form, db)
