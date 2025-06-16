import logging
from pydantic import BaseModel, Field
from typing import List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import rename_sites_without_approval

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


class NoApproveRenameSitesForm(BaseModel):
    """Request model for renaming sites without approval"""
    site_renames: List[SiteRenameItem] = Field(..., description="List of sites to rename with their new names")
    reason: str = Field(..., description="Reason for rename")
    user_id: int = Field(..., description="ID of the user performing the rename")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_renames": [
                    {"site_id": 1001, "new_name": "Mayo Clinic Rochester"},
                    {"site_id": 1002, "new_name": "Cleveland Clinic Main Campus"},
                    {"site_id": 1003, "new_name": "Johns Hopkins Hospital"}
                ],
                "reason": "Admin rename - official name changes",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveRenameSitesForm, db: DBSession):
    """Rename sites immediately without approval workflow"""
    try:
        # Convert SiteRenameItem objects to dictionaries for the utility function
        site_renames_dict = [
            {"site_id": item.site_id, "new_name": item.new_name}
            for item in form.site_renames
        ]
        
        # Call the utility function
        result = await rename_sites_without_approval(
            db=db,
            site_renames=site_renames_dict,
            reason=form.reason,
            renamed_by=form.user_id
        )
        
        if result["success"]:
            await db.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "successful_renames": result["successful_renames"],
                    "failed_renames": result["failed_renames"],
                    "total_requested": result["total_requested"],
                    "total_successful": result["total_successful"],
                    "total_failed": result["total_failed"]
                }
            )
        else:
            await db.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result.get("error", "Failed to rename sites"),
                data={
                    "failed_renames": result.get("failed_renames", []),
                    "total_requested": result.get("total_requested", len(form.site_renames)),
                    "total_failed": result.get("total_failed", len(form.site_renames))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in no-approval site rename handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error renaming sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test with multiple sites
    request = NoApproveRenameSitesForm(
        site_renames=[
            {"site_id": 16316, "new_name": "Arthrosi Investigative Site"},
        ],
        reason="Test immediate rename",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Multiple sites rename result:")
    print(result)