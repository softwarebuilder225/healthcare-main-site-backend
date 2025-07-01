import logging
from pydantic import BaseModel, Field
from typing import List

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import merge_sites_without_approval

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


class NoApproveMergeSitesForm(BaseModel):
    """Request model for merging sites without approval"""
    site_merges: List[SiteMergeItem] = Field(..., description="List of site merges to perform immediately")
    reason: str = Field(..., description="Reason for merge")
    user_id: int = Field(..., description="ID of the user performing the merge")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_merges": [
                    {"child_site_id": 1002, "parent_site_id": 1001},
                    {"child_site_id": 1003, "parent_site_id": 1001}
                ],
                "reason": "Admin merge - duplicate sites cleanup",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveMergeSitesForm, db: DBSession):
    """Merge sites immediately without approval workflow"""
    try:
        # Convert SiteMergeItem objects to dictionaries for the utility function
        site_merges_dict = [
            {"child_site_id": item.child_site_id, "parent_site_id": item.parent_site_id}
            for item in form.site_merges
        ]
        
        # Call the utility function
        result = await merge_sites_without_approval(
            db=db,
            site_merges=site_merges_dict,
            reason=form.reason,
            merged_by=form.user_id
        )
        
        if result["success"]:
            await db.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "successful_merges": result["successful_merges"],
                    "failed_merges": result["failed_merges"],
                    "total_requested": result["total_requested"],
                    "total_successful": result["total_successful"],
                    "total_failed": result["total_failed"]
                }
            )
        else:
            await db.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result.get("error", "Failed to merge sites"),
                data={
                    "failed_merges": result.get("failed_merges", []),
                    "total_requested": result.get("total_requested", len(form.site_merges)),
                    "total_failed": result.get("total_failed", len(form.site_merges))
                }
            )
            
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in no-approval site merge handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error merging sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = NoApproveMergeSitesForm(
        site_merges=[
            {"child_site_id": 198, "parent_site_id": 183}
        ],
        reason="Test immediate merge",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Merge result:")
    print(result)