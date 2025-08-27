import logging
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import delete_sites_without_approval

logger = logging.getLogger(__name__)


class NoApproveDeleteSitesForm(BaseModel):
    """Request model for deleting sites without approval"""
    site_ids: List[int] = Field(..., description="List of site IDs to delete immediately")
    reason: str = Field(..., description="Reason for deletion")
    user_id: Optional[int] = Field(None, description="ID of the user performing the deletion")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_ids": [1001, 1002, 1003],
                "reason": "Admin deletion - duplicate entries",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveDeleteSitesForm, db: DBSession):
    """Delete sites immediately without approval workflow"""
    try:
        # Call the utility function
        result = await delete_sites_without_approval(
            db=db,
            site_ids=form.site_ids,
            reason=form.reason,
            deleted_by=form.user_id
        )
        
        if result["success"]:
            await db.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "successful_deletions": result["successful_deletions"],
                    "failed_deletions": result["failed_deletions"],
                    "total_requested": result["total_requested"],
                    "total_successful": result["total_successful"],
                    "total_failed": result["total_failed"]
                }
            )
        else:
            await db.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result.get("error", "Failed to delete sites"),
                data={
                    "failed_deletions": result.get("failed_deletions", []),
                    "total_requested": result.get("total_requested", len(form.site_ids)),
                    "total_failed": result.get("total_failed", len(form.site_ids))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in no-approval site deletion handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error deleting sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test with multiple sites
    request = NoApproveDeleteSitesForm(
        site_ids=[16],
        reason="Test immediate deletion",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Multiple sites deletion result:")
    print(result)
    