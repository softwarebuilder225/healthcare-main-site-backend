import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationVisibility, CurationStatus, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class SubmitDeleteSitesForm(BaseModel):
    """Request model for submitting sites for deletion"""
    site_ids    : List[int] = Field(..., description="List of site IDs to submit for deletion")
    reason      : str = Field(..., description="Reason for deletion")
    user_id     : Optional[int] = Field(None, description="ID of the user submitting the deletion")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_ids": [1001, 1002, 1003],
                "reason": "Duplicate facility entries",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitDeleteSitesForm, db: DBSession):
    """Submit sites for deletion review"""
    try:
        successful_submissions  = []
        failed_submissions      = []
        
        for site_id in form.site_ids:
            try:
                # Step 1: Find the site and get its kitsa_id
                site_query = select(KitsaSite).where(KitsaSite.id == site_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_submissions.append({
                        "site_id": site_id,
                        "error": f"Site with ID {site_id} not found"
                    })
                    continue
                
                kitsa_id = site.kitsa_id
                
                # Step 2: Check if there are any existing pending records for this kitsa_id
                pending_query = select(SiteCurationVisibility).where(
                    and_(
                        SiteCurationVisibility.kitsa_id == kitsa_id,
                        SiteCurationVisibility.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                existing_pending = pending_result.scalar_one_or_none()
                
                if existing_pending:
                    failed_submissions.append({
                        "site_id": site_id,
                        "kitsa_id": kitsa_id,
                        "error": f"Site {kitsa_id} already has pending curation changes"
                    })
                    continue
                
                # Step 3: Add new SiteCurationVisibility record with PENDING status
                new_visibility = SiteCurationVisibility(
                    kitsa_id=kitsa_id,
                    is_visible=False,
                    is_current=False,
                    change_reason=form.reason,
                    status=CurationVerificationStatus.PENDING
                )
                db.add(new_visibility)
                
                successful_submissions.append({
                    "site_id": site_id,
                    "kitsa_id": kitsa_id,
                    "profile_id": site.profile_id
                })
                
                logger.info(f"Successfully submitted site {site_id} (kitsa_id: {kitsa_id}) for deletion by user {form.user_id}")
                
            except Exception as e:
                failed_submissions.append({
                    "site_id": site_id,
                    "error": f"Error processing site {site_id}: {str(e)}"
                })
                logger.error(f"Error submitting site {site_id} for deletion: {str(e)}")
        
        # Commit all successful changes
        if successful_submissions:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_submissions else ResponseStatus.ERROR,
            message=f"Submitted {len(successful_submissions)} sites for deletion, {len(failed_submissions)} failed",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": failed_submissions,
                "total_requested": len(form.site_ids),
                "total_successful": len(successful_submissions),
                "total_failed": len(failed_submissions)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for deletion: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for deletion: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitDeleteSitesForm(
        site_ids=[1],
        reason="Test deletion submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)