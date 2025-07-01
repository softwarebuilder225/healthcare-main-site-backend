import logging
from pydantic import BaseModel, Field
from typing import List
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMerge, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class SiteMergeItem(BaseModel):
    """Individual site merge item"""
    child_site_id: int = Field(..., description="Site ID that will be merged (child)")
    parent_site_id: int = Field(..., description="Site ID to merge into (parent)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "child_site_id": 1002,
                "parent_site_id": 1001
            }
        }
    }


class SubmitMergeSitesForm(BaseModel):
    """Request model for submitting sites for merge"""
    site_merges: List[SiteMergeItem] = Field(..., description="List of site merges to submit")
    reason: str = Field(..., description="Reason for merge")
    user_id: int = Field(..., description="ID of the user submitting the merge")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_merges": [
                    {"child_site_id": 1002, "parent_site_id": 1001},
                    {"child_site_id": 1003, "parent_site_id": 1001}
                ],
                "reason": "Duplicate sites found - merging into primary location",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitMergeSitesForm, db: DBSession):
    """Submit sites for merge review"""
    try:
        successful_submissions = []
        failed_submissions = []
        
        for site_merge in form.site_merges:
            try:
                child_site_id = site_merge.child_site_id
                parent_site_id = site_merge.parent_site_id
                
                # Validation: child and parent cannot be the same
                if child_site_id == parent_site_id:
                    failed_submissions.append({
                        "child_site_id": child_site_id,
                        "parent_site_id": parent_site_id,
                        "error": "Child and parent site cannot be the same"
                    })
                    continue
                
                # Step 1: Find both sites and get their kitsa_ids
                child_site_query = select(KitsaSite).where(KitsaSite.id == child_site_id)
                child_site_result = await db.execute(child_site_query)
                child_site = child_site_result.scalar_one_or_none()
                
                parent_site_query = select(KitsaSite).where(KitsaSite.id == parent_site_id)
                parent_site_result = await db.execute(parent_site_query)
                parent_site = parent_site_result.scalar_one_or_none()
                
                if not child_site:
                    failed_submissions.append({
                        "child_site_id": child_site_id,
                        "parent_site_id": parent_site_id,
                        "error": f"Child site with ID {child_site_id} not found"
                    })
                    continue
                    
                if not parent_site:
                    failed_submissions.append({
                        "child_site_id": child_site_id,
                        "parent_site_id": parent_site_id,
                        "error": f"Parent site with ID {parent_site_id} not found"
                    })
                    continue
                
                child_kitsa_id = child_site.kitsa_id
                parent_kitsa_id = parent_site.kitsa_id
                
                # Step 2: Check if there are any existing pending merge records for this child
                pending_query = select(SiteCurationMerge).where(
                    and_(
                        SiteCurationMerge.kitsa_id == child_kitsa_id,
                        SiteCurationMerge.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                existing_pending = pending_result.scalar_one_or_none()
                
                if existing_pending:
                    failed_submissions.append({
                        "child_site_id": child_site_id,
                        "parent_site_id": parent_site_id,
                        "child_kitsa_id": child_kitsa_id,
                        "parent_kitsa_id": parent_kitsa_id,
                        "error": f"Child site {child_kitsa_id} already has pending merge curation changes"
                    })
                    continue
                
                # Step 3: Check if child is already merged
                existing_merge_query = select(SiteCurationMerge).where(
                    and_(
                        SiteCurationMerge.kitsa_id == child_kitsa_id,
                        SiteCurationMerge.status == CurationVerificationStatus.APPROVED
                    )
                )
                existing_merge_result = await db.execute(existing_merge_query)
                existing_merge = existing_merge_result.scalar_one_or_none()
                
                if existing_merge:
                    failed_submissions.append({
                        "child_site_id": child_site_id,
                        "parent_site_id": parent_site_id,
                        "child_kitsa_id": child_kitsa_id,
                        "parent_kitsa_id": parent_kitsa_id,
                        "error": f"Child site {child_kitsa_id} is already merged into {existing_merge.target_kitsa_id}"
                    })
                    continue
                
                # Step 4: Add new SiteCurationMerge record with PENDING status
                new_merge_record = SiteCurationMerge(
                    kitsa_id=child_kitsa_id,
                    target_kitsa_id=parent_kitsa_id,
                    is_current=False,
                    change_reason=form.reason,
                    status=CurationVerificationStatus.PENDING
                )
                db.add(new_merge_record)
                
                successful_submissions.append({
                    "child_site_id": child_site_id,
                    "parent_site_id": parent_site_id,
                    "child_kitsa_id": child_kitsa_id,
                    "parent_kitsa_id": parent_kitsa_id,
                    "child_profile_id": child_site.profile_id,
                    "parent_profile_id": parent_site.profile_id
                })
                
                logger.info(f"Successfully submitted merge of site {child_site_id} (kitsa_id: {child_kitsa_id}) into site {parent_site_id} (kitsa_id: {parent_kitsa_id}) by user {form.user_id}")
                
            except Exception as e:
                failed_submissions.append({
                    "child_site_id": site_merge.child_site_id,
                    "parent_site_id": site_merge.parent_site_id,
                    "error": f"Error processing merge {site_merge.child_site_id} -> {site_merge.parent_site_id}: {str(e)}"
                })
                logger.error(f"Error submitting merge {site_merge.child_site_id} -> {site_merge.parent_site_id}: {str(e)}")
        
        # Commit all successful changes
        if successful_submissions:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_submissions else ResponseStatus.ERROR,
            message=f"Submitted {len(successful_submissions)} site merges, {len(failed_submissions)} failed",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": failed_submissions,
                "total_requested": len(form.site_merges),
                "total_successful": len(successful_submissions),
                "total_failed": len(failed_submissions)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for merge: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for merge: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitMergeSitesForm(
        site_merges=[
            {"child_site_id": 144, "parent_site_id": 170}
        ],
        reason="Test merge submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)