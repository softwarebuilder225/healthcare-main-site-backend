import logging
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.multi_db_dependencies import WebsiteDB, PortalDB
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import merge_sites_without_approval

logger = logging.getLogger(__name__)


class NoApproveMergeSitesForm(BaseModel):
    """Request model for merging sites without approval"""
    parent_site_id: int = Field(..., description="Parent site ID to merge all children into")
    child_site_ids: List[int] = Field(..., description="List of child site IDs to merge into parent")
    reason: str = Field(..., description="Reason for merge")
    user_id: Optional[int] = Field(None, description="ID of the user performing the merge")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "parent_site_id": 1001,
                "child_site_ids": [1002, 1003, 1004],
                "reason": "Admin merge - duplicate sites cleanup",
                "user_id": 123
            }
        }
    }


async def handler(form: NoApproveMergeSitesForm, db_t: PortalDB, db_m: WebsiteDB):
    """Merge sites immediately without approval workflow - All or nothing approach"""
    try:
        # Validate that child_site_ids is not empty
        if not form.child_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No child site IDs provided",
                data=None
            )
        
        # Validate that parent is not in children list
        if form.parent_site_id in form.child_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Parent site ID {form.parent_site_id} cannot be in child site IDs list",
                data=None
            )
        
        # Call the utility function with the correct signature
        # The utility function already implements strict all-or-nothing validation and optimized queries
        # Use default skip_merge_records=False for immediate merge (creates new APPROVED records)
        result = await merge_sites_without_approval(
            db_m=db_m,
            db_t=db_t,
            child_site_ids=form.child_site_ids,
            parent_site_id=form.parent_site_id,
            reason=form.reason,
            merged_by=form.user_id,
            skip_merge_records=False  # Create new APPROVED merge records for immediate merge
        )
        
        if result["success"]:
            await db_m.commit()
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "successful_merges": result["successful_merges"],
                    "failed_merges": result["failed_merges"],
                    "parent_site_id": result["parent_site_id"],
                    "total_requested": result["total_requested"],
                    "total_successful": result["total_successful"],
                    "total_failed": result["total_failed"],
                    "total_mappings_transferred": result["total_mappings_transferred"],
                    "children_deleted": result["children_deleted"],
                    "masters_updated": result["masters_updated"],
                    "redirected_children": result["redirected_children"]
                }
            )
        else:
            await db_m.rollback()
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Merge operation failed - entire batch rolled back: {result.get('error', 'Unknown error')}",
                data={
                    "error": result.get('error'),
                    "total_requested": result.get("total_requested", len(form.child_site_ids)),
                    "total_successful": 0,
                    "total_failed": result.get("total_failed", len(form.child_site_ids))
                }
            )
            
    except Exception as e:
        await db_m.rollback()
        logger.error(f"Error in no-approval site merge handler: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error merging sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = NoApproveMergeSitesForm(
        parent_site_id=150124,
        child_site_ids=[152307, 151348, 152212],
        reason="Test immediate merge",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print("Merge result:")
    print(result)