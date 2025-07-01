import logging
from pydantic import BaseModel, Field
from typing import List
from sqlalchemy import select, update, and_, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaCtGovSiteMapping
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationMerge, CurationVerificationStatus, CurationStatus
)

logger = logging.getLogger(__name__)


class ApproveMergeSitesForm(BaseModel):
    """Request model for approving site merges"""
    child_kitsa_ids: List[str] = Field(..., description="List of child Kitsa IDs to approve for merge")
    user_id: int = Field(..., description="ID of the user approving the merges")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "child_kitsa_ids": ["KS-12345678", "KS-87654321"],
                "user_id": 123
            }
        }
    }


async def handler(form: ApproveMergeSitesForm, db: DBSession):
    """Approve pending site merges"""
    try:
        successful_approvals = []
        failed_approvals = []
        
        for child_kitsa_id in form.child_kitsa_ids:
            try:
                # Step 1: Find the pending merge record
                pending_query = select(SiteCurationMerge).where(
                    and_(
                        SiteCurationMerge.kitsa_id == child_kitsa_id,
                        SiteCurationMerge.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                pending_record = pending_result.scalar_one_or_none()
                
                if not pending_record:
                    failed_approvals.append({
                        "child_kitsa_id": child_kitsa_id,
                        "error": f"No pending merge found for {child_kitsa_id}"
                    })
                    continue
                
                parent_kitsa_id = pending_record.target_kitsa_id
                
                # Step 2: Find the associated child site
                child_site_query = select(KitsaSite).where(KitsaSite.kitsa_id == child_kitsa_id)
                child_site_result = await db.execute(child_site_query)
                child_site = child_site_result.scalar_one_or_none()
                
                if not child_site:
                    failed_approvals.append({
                        "child_kitsa_id": child_kitsa_id,
                        "parent_kitsa_id": parent_kitsa_id,
                        "error": f"Child site with Kitsa ID {child_kitsa_id} not found"
                    })
                    continue
                
                # Step 3: Check if parent site exists
                parent_site_query = select(KitsaSite).where(KitsaSite.kitsa_id == parent_kitsa_id)
                parent_site_result = await db.execute(parent_site_query)
                parent_site = parent_site_result.scalar_one_or_none()
                
                if not parent_site:
                    failed_approvals.append({
                        "child_kitsa_id": child_kitsa_id,
                        "parent_kitsa_id": parent_kitsa_id,
                        "error": f"Parent site with Kitsa ID {parent_kitsa_id} not found"
                    })
                    continue
                
                # Step 4: Handle chain merging - check if child was previously a parent
                existing_children_query = select(SiteCurationMerge).where(
                    and_(
                        SiteCurationMerge.target_kitsa_id == child_kitsa_id,
                        SiteCurationMerge.status == CurationVerificationStatus.APPROVED
                    )
                )
                existing_children_result = await db.execute(existing_children_query)
                existing_children = existing_children_result.scalars().all()
                
                # Update all previous children to point to the new parent
                for child_record in existing_children:
                    update_child_stmt = (
                        update(SiteCurationMerge)
                        .where(SiteCurationMerge.id == child_record.id)
                        .values(target_kitsa_id=parent_kitsa_id)
                    )
                    await db.execute(update_child_stmt)
                    logger.info(f"Updated merge chain: {child_record.kitsa_id} now points to {parent_kitsa_id} instead of {child_kitsa_id}")
                
                # Step 5: Handle ctgov site mappings - transfer from child to parent
                ctgov_mappings_query = select(KitsaCtGovSiteMapping).where(
                    KitsaCtGovSiteMapping.site_id == child_site.id
                )
                ctgov_mappings_result = await db.execute(ctgov_mappings_query)
                ctgov_mappings = ctgov_mappings_result.scalars().all()
                
                transferred_mappings = []
                for mapping in ctgov_mappings:
                    # Transfer the mapping to parent site (no need to check for duplicates due to unique constraint)
                    update_mapping_stmt = (
                        update(KitsaCtGovSiteMapping)
                        .where(KitsaCtGovSiteMapping.id == mapping.id)
                        .values(site_id=parent_site.id)
                    )
                    await db.execute(update_mapping_stmt)
                    transferred_mappings.append({
                        "ctgov_facility_id": mapping.ctgov_facility_id,
                        "confidence_score": mapping.confidence_score
                    })
                    logger.info(f"Transferred ctgov mapping for facility {mapping.ctgov_facility_id} from child site {child_site.id} to parent site {parent_site.id}")
                
                # Step 6: Set existing SiteCurationMerge records for this child to is_current = False
                update_merge_stmt = (
                    update(SiteCurationMerge)
                    .where(
                        and_(
                            SiteCurationMerge.kitsa_id == child_kitsa_id,
                            SiteCurationMerge.is_current == True
                        )
                    )
                    .values(is_current=False)
                )
                await db.execute(update_merge_stmt)
                
                # Step 7: Update the pending record to be current and approved
                update_pending_stmt = (
                    update(SiteCurationMerge)
                    .where(SiteCurationMerge.id == pending_record.id)
                    .values(
                        is_current=True,
                        status=CurationVerificationStatus.APPROVED
                    )
                )
                await db.execute(update_pending_stmt)
                
                # Step 8: Update SiteCurationMaster for child to MERGED status
                update_master_stmt = (
                    update(SiteCurationMaster)
                    .where(SiteCurationMaster.kitsa_id == child_kitsa_id)
                    .values(action_type=CurationStatus.MERGED)
                )
                await db.execute(update_master_stmt)
                
                # Step 9: Delete the child site from KitsaSite
                delete_site_stmt = delete(KitsaSite).where(KitsaSite.id == child_site.id)
                await db.execute(delete_site_stmt)
                
                successful_approvals.append({
                    "child_kitsa_id": child_kitsa_id,
                    "parent_kitsa_id": parent_kitsa_id,
                    "child_site_id": child_site.id,
                    "parent_site_id": parent_site.id,
                    "child_profile_id": child_site.profile_id,
                    "parent_profile_id": parent_site.profile_id,
                    "redirected_children": len(existing_children),
                    "transferred_ctgov_mappings": transferred_mappings,
                    "total_ctgov_mappings_processed": len(ctgov_mappings)
                })
                
                logger.info(f"Successfully approved merge of site {child_site.id} (kitsa_id: {child_kitsa_id}) into site {parent_site.id} (kitsa_id: {parent_kitsa_id}) by user {form.user_id}. Processed {len(ctgov_mappings)} ctgov mappings.")
                
            except Exception as e:
                failed_approvals.append({
                    "child_kitsa_id": child_kitsa_id,
                    "error": f"Error processing {child_kitsa_id}: {str(e)}"
                })
                logger.error(f"Error approving merge for {child_kitsa_id}: {str(e)}")
        
        # Commit all successful changes
        if successful_approvals:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_approvals else ResponseStatus.ERROR,
            message=f"Approved {len(successful_approvals)} site merges, {len(failed_approvals)} failed",
            data={
                "successful_approvals": successful_approvals,
                "failed_approvals": failed_approvals,
                "total_requested": len(form.child_kitsa_ids),
                "total_successful": len(successful_approvals),
                "total_failed": len(failed_approvals)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error approving site merges: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error approving site merges: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ApproveMergeSitesForm(
        child_kitsa_ids=["KS-6E791F1E"],
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)