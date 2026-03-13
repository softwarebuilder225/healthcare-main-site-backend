import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, update, and_

from common.db.multi_db_dependencies import WebsiteDB, PortalDB
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationMerge, CurationVerificationStatus, CurationStatus
)

from common.utils.utils_site_curation import merge_sites_without_approval

logger = logging.getLogger(__name__)


class ApproveMergeSitesForm(BaseModel):
    """Request model for approving site merges"""
    child_kitsa_ids: List[str] = Field(..., description="List of child Kitsa IDs to approve for merge into the same parent")
    user_id: Optional[int] = Field(None, description="ID of the user approving the merges")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "child_kitsa_ids": ["KS-12345678", "KS-87654321", "KS-11111111"],
                "user_id": 123
            }
        }
    }


async def handler(form: ApproveMergeSitesForm, db_t: PortalDB, db_m: WebsiteDB):
    """Approve pending site merges - All or nothing approach"""
    try:
        if not form.child_kitsa_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No child Kitsa IDs provided",
                data=None
            )
        
        # STRICT VALIDATION PHASE - Any failure causes complete rollback
        validation_errors = []
        
        # Get all pending merge records for ALL children in one query
        pending_merges_query = select(SiteCurationMerge).where(
            and_(
                SiteCurationMerge.kitsa_id.in_(form.child_kitsa_ids),
                SiteCurationMerge.status == CurationVerificationStatus.PENDING
            )
        )
        pending_merges_result = await db_m.execute(pending_merges_query)
        pending_merges = pending_merges_result.scalars().all()
        pending_merges_by_kitsa = {merge.kitsa_id: merge for merge in pending_merges}
        
        # Validate all pending records exist and get parent info
        parent_kitsa_id = None
        for child_kitsa_id in form.child_kitsa_ids:
            pending_record = pending_merges_by_kitsa.get(child_kitsa_id)
            if not pending_record:
                validation_errors.append(f"No pending merge found for {child_kitsa_id}")
                break
            
            current_parent_kitsa_id = pending_record.target_kitsa_id
            if parent_kitsa_id is None:
                parent_kitsa_id = current_parent_kitsa_id
            elif parent_kitsa_id != current_parent_kitsa_id:
                validation_errors.append(f"Child {child_kitsa_id} has different parent {current_parent_kitsa_id}, expected {parent_kitsa_id}")
                break
        
        # If validation failed, abort early
        if validation_errors:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Validation failed - aborting entire batch operation: {'; '.join(validation_errors)}",
                data={
                    "validation_errors": validation_errors,
                    "total_requested": len(form.child_kitsa_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_kitsa_ids)
                }
            )
        
        # Get ALL sites (children + parent) in one query and separate using Python
        all_kitsa_ids = form.child_kitsa_ids + [parent_kitsa_id]
        all_sites_query = select(KitsaSite).where(KitsaSite.kitsa_id.in_(all_kitsa_ids))
        all_sites_result = await db_m.execute(all_sites_query)
        all_sites = all_sites_result.scalars().all()
        sites_by_kitsa = {site.kitsa_id: site for site in all_sites}
        
        # Separate parent and child sites using Python
        parent_site = sites_by_kitsa.get(parent_kitsa_id)
        child_sites = [sites_by_kitsa.get(child_id) for child_id in form.child_kitsa_ids]
        
        # Final validation - ensure all sites exist
        if not parent_site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Parent site with Kitsa ID {parent_kitsa_id} not found - aborting entire batch operation",
                data={
                    "validation_errors": [f"Parent site {parent_kitsa_id} not found"],
                    "total_requested": len(form.child_kitsa_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_kitsa_ids)
                }
            )
        
        missing_children = [child_id for child_id, child_site in zip(form.child_kitsa_ids, child_sites) if child_site is None]
        if missing_children:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Child sites not found - aborting entire batch operation: {missing_children}",
                data={
                    "validation_errors": [f"Child sites not found: {missing_children}"],
                    "total_requested": len(form.child_kitsa_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_kitsa_ids)
                }
            )
        
        # Extract site IDs for merge operation
        parent_site_id = parent_site.id
        child_site_ids = [site.id for site in child_sites]
        
        # EXECUTION PHASE - All validations passed, execute the merge
        try:
            # Import the utility function
            
            # Call utility function with skip_merge_records=True since we'll handle merge records ourselves
            merge_result = await merge_sites_without_approval(
                db_m=db_m,
                db_t=db_t,
                child_site_ids=child_site_ids,
                parent_site_id=parent_site_id,
                reason=f"Approved merge by user {form.user_id}",
                merged_by=form.user_id,
                skip_merge_records=True  # We'll handle PENDING -> APPROVED transition ourselves
            )
            
            if not merge_result["success"]:
                await db_m.rollback()
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Merge execution failed - entire batch rolled back: {merge_result.get('error', 'Unknown error')}",
                    data={
                        "execution_error": merge_result.get('error'),
                        "total_requested": len(form.child_kitsa_ids),
                        "total_successful": 0,
                        "total_failed": len(form.child_kitsa_ids)
                    }
                )
            
            # Now handle the PENDING -> APPROVED transition for merge records
            # Update pending records to approved status and make them current
            update_pending_stmt = (
                update(SiteCurationMerge)
                .where(
                    and_(
                        SiteCurationMerge.kitsa_id.in_(form.child_kitsa_ids),
                        SiteCurationMerge.status == CurationVerificationStatus.PENDING
                    )
                )
                .values(
                    is_current=True,
                    status=CurationVerificationStatus.APPROVED
                )
            )
            await db_m.execute(update_pending_stmt)
            
            # Build successful approvals from merge result
            successful_approvals = [
                {
                    "child_kitsa_id": merge["child_kitsa_id"],
                    "parent_kitsa_id": parent_kitsa_id,
                    "child_site_id": merge["child_site_id"],
                    "parent_site_id": parent_site_id,
                    "child_profile_id": merge["child_profile_id"],
                    "parent_profile_id": merge["parent_profile_id"],
                    "merged_at": merge["merged_at"]
                }
                for merge in merge_result["successful_merges"]
            ]
            
            await db_m.commit()
            
            logger.info(f"Successfully approved and executed merge of {len(successful_approvals)} sites into {parent_site_id} by user {form.user_id}")
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"Successfully approved and executed merge of all {len(successful_approvals)} sites into parent {parent_site_id}",
                data={
                    "successful_approvals": successful_approvals,
                    "failed_approvals": [],
                    "parent_site_id": parent_site_id,
                    "parent_kitsa_id": parent_kitsa_id,
                    "total_requested": len(form.child_kitsa_ids),
                    "total_successful": len(successful_approvals),
                    "total_failed": 0,
                    "total_mappings_transferred": merge_result["total_mappings_transferred"],
                    "children_deleted": merge_result["children_deleted"],
                    "masters_updated": merge_result["masters_updated"],
                    "redirected_children": merge_result["redirected_children"]
                }
            )
                    
        except Exception as e:
            await db_m.rollback()
            logger.error(f"Error executing merge: {str(e)}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Error executing merge - entire batch rolled back: {str(e)}",
                data={
                    "execution_error": str(e),
                    "total_requested": len(form.child_kitsa_ids),
                    "total_successful": 0,
                    "total_failed": len(form.child_kitsa_ids)
                }
            )
        
    except Exception as e:
        await db_m.rollback()
        logger.error(f"Error approving site merges: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error approving site merges: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ApproveMergeSitesForm(
        child_kitsa_ids=['ks-73eead03'],
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev', db= 'mt')
    print(result)