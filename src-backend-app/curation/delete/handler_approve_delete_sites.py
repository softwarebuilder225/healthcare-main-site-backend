import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, update, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationVisibility, CurationStatus, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class ApproveDeleteSitesForm(BaseModel):
    """Request model for approving site deletions"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to approve for deletion")
    user_id: Optional[int] = Field(None, description="ID of the user approving the deletions")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-12345678", "KS-87654321", "KS-11111111"],
                "user_id": 123
            }
        }
    }


async def handler(form: ApproveDeleteSitesForm, db: DBSession):
    """Approve pending site deletions"""
    try:
        successful_approvals = []
        failed_approvals = []
        
        for kitsa_id in form.kitsa_ids:
            try:
                # Step 1: Find the pending deletion record
                pending_query = select(SiteCurationVisibility).where(
                    and_(
                        SiteCurationVisibility.kitsa_id == kitsa_id,
                        SiteCurationVisibility.status == CurationVerificationStatus.PENDING,
                        SiteCurationVisibility.is_visible == False
                    )
                )
                pending_result = await db.execute(pending_query)
                pending_record = pending_result.scalar_one_or_none()
                
                if not pending_record:
                    failed_approvals.append({
                        "kitsa_id": kitsa_id,
                        "error": f"No pending deletion found for {kitsa_id}"
                    })
                    continue
                
                # Step 2: Find the associated site
                site_query = select(KitsaSite).where(KitsaSite.kitsa_id == kitsa_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_approvals.append({
                        "kitsa_id": kitsa_id,
                        "error": f"Site with Kitsa ID {kitsa_id} not found"
                    })
                    continue
                
                # Step 3: Delete the KitsaSite record FIRST (before updating curation records)
                # This ensures if deletion fails, we don't have inconsistent curation state
                try:
                    await db.delete(site)
                    await db.flush()  # Ensure the delete is executed
                except Exception as delete_error:
                    logger.error(f"Failed to delete KitsaSite record {site.id}: {delete_error}")
                    raise delete_error
                
                # Step 4: Set existing SiteCurationVisibility records to is_current = False
                update_visibility_stmt = (
                    update(SiteCurationVisibility)
                    .where(
                        and_(
                            SiteCurationVisibility.kitsa_id == kitsa_id,
                            SiteCurationVisibility.is_current == True
                        )
                    )
                    .values(is_current=False)
                )
                await db.execute(update_visibility_stmt)
                
                # Step 5: Update the pending record to be current and approved
                update_pending_stmt = (
                    update(SiteCurationVisibility)
                    .where(SiteCurationVisibility.id == pending_record.id)
                    .values(
                        is_current=True,
                        status=CurationVerificationStatus.APPROVED
                    )
                )
                await db.execute(update_pending_stmt)
                
                # Step 6: Update SiteCurationMaster action_type to DELETED
                update_master_stmt = (
                    update(SiteCurationMaster)
                    .where(SiteCurationMaster.kitsa_id == kitsa_id)
                    .values(action_type=CurationStatus.DELETED)
                )
                await db.execute(update_master_stmt)
                
                successful_approvals.append({
                    "kitsa_id": kitsa_id,
                    "site_id": site.id,
                    "profile_id": site.profile_id
                })
                
                logger.info(f"Successfully approved deletion of site {site.id} (kitsa_id: {kitsa_id}) by user {form.user_id}")
                
            except Exception as e:
                failed_approvals.append({
                    "kitsa_id": kitsa_id,
                    "error": f"Error processing {kitsa_id}: {str(e)}"
                })
                logger.error(f"Error approving deletion for {kitsa_id}: {str(e)}")
        
        # Only commit if ALL sites were processed successfully
        # This ensures atomicity - either all succeed or all fail
        if failed_approvals:
            await db.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Failed to approve deletions. {len(failed_approvals)} sites failed, rolling back all changes.",
                data={
                    "successful_approvals": [],  # Nothing committed
                    "failed_approvals": failed_approvals,
                    "total_requested": len(form.kitsa_ids),
                    "total_successful": 0,
                    "total_failed": len(failed_approvals)
                }
            )
        
        # All sites processed successfully, commit all changes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully approved {len(successful_approvals)} site deletions",
            data={
                "successful_approvals": successful_approvals,
                "failed_approvals": [],
                "total_requested": len(form.kitsa_ids),
                "total_successful": len(successful_approvals),
                "total_failed": 0
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error approving site deletions: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error approving site deletions: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = ApproveDeleteSitesForm(
        kitsa_ids=["KS-178EAD8E"],
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)