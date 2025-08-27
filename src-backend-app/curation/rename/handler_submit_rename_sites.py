import logging
from pydantic import BaseModel, Field
from typing import List, Optional
from sqlalchemy import select, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite
from common.sqlalchemy_models.sites.curation import (
    SiteCurationMaster, SiteCurationName, CurationVerificationStatus
)

logger = logging.getLogger(__name__)


class SiteRenameItem(BaseModel):
    """Individual site rename item"""
    site_id: int = Field(..., description="Site ID to rename")
    new_name: str = Field(..., description="New name for this site")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1001,
                "new_name": "Updated Medical Center"
            }
        }
    }


class SubmitRenameSitesForm(BaseModel):
    """Request model for submitting sites for rename"""
    site_renames: List[SiteRenameItem] = Field(..., description="List of sites to rename with their new names")
    reason: str = Field(..., description="Reason for rename")
    user_id: Optional[int] = Field(None, description="ID of the user submitting the rename")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_renames": [
                    {"site_id": 1001, "new_name": "Mayo Clinic Rochester"},
                    {"site_id": 1002, "new_name": "Cleveland Clinic Main Campus"},
                    {"site_id": 1003, "new_name": "Johns Hopkins Hospital"}
                ],
                "reason": "Official name changes from facility registrations",
                "user_id": 123
            }
        }
    }


async def handler(form: SubmitRenameSitesForm, db: DBSession):
    """Submit sites for rename review"""
    try:
        successful_submissions = []
        failed_submissions = []
        
        for site_rename in form.site_renames:
            try:
                site_id = site_rename.site_id
                new_name = site_rename.new_name
                
                # Step 1: Find the site and get its kitsa_id
                site_query = select(KitsaSite).where(KitsaSite.id == site_id)
                site_result = await db.execute(site_query)
                site = site_result.scalar_one_or_none()
                
                if not site:
                    failed_submissions.append({
                        "site_id": site_id,
                        "new_name": new_name,
                        "error": f"Site with ID {site_id} not found"
                    })
                    continue
                
                kitsa_id = site.kitsa_id
                
                # Step 2: Check if there are any existing pending records for this kitsa_id
                pending_query = select(SiteCurationName).where(
                    and_(
                        SiteCurationName.kitsa_id == kitsa_id,
                        SiteCurationName.status == CurationVerificationStatus.PENDING
                    )
                )
                pending_result = await db.execute(pending_query)
                existing_pending = pending_result.scalar_one_or_none()
                
                if existing_pending:
                    failed_submissions.append({
                        "site_id": site_id,
                        "kitsa_id": kitsa_id,
                        "new_name": new_name,
                        "error": f"Site {kitsa_id} already has pending name curation changes"
                    })
                    continue
                
                # Step 3: Add new SiteCurationName record with PENDING status
                new_name_record = SiteCurationName(
                    kitsa_id=kitsa_id,
                    name=new_name,
                    is_current=False,
                    change_reason=form.reason,
                    status=CurationVerificationStatus.PENDING
                )
                db.add(new_name_record)
                
                successful_submissions.append({
                    "site_id": site_id,
                    "kitsa_id": kitsa_id,
                    "profile_id": site.profile_id,
                    "new_name": new_name
                })
                
                logger.info(f"Successfully submitted site {site_id} (kitsa_id: {kitsa_id}) for rename to '{new_name}' by user {form.user_id}")
                
            except Exception as e:
                failed_submissions.append({
                    "site_id": site_rename.site_id,
                    "new_name": site_rename.new_name,
                    "error": f"Error processing site {site_rename.site_id}: {str(e)}"
                })
                logger.error(f"Error submitting site {site_rename.site_id} for rename: {str(e)}")
        
        # Commit all successful changes
        if successful_submissions:
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS if successful_submissions else ResponseStatus.ERROR,
            message=f"Submitted {len(successful_submissions)} sites for rename, {len(failed_submissions)} failed",
            data={
                "successful_submissions": successful_submissions,
                "failed_submissions": failed_submissions,
                "total_requested": len(form.site_renames),
                "total_successful": len(successful_submissions),
                "total_failed": len(failed_submissions)
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error submitting sites for rename: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error submitting sites for rename: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SubmitRenameSitesForm(
        site_renames=[
            {"site_id": 33, "new_name": "Collaborative Nueroscience Network, LLC"},
        ],
        reason="Test rename submission",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)