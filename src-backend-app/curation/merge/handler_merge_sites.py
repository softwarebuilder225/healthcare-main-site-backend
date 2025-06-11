import logging
from pydantic import BaseModel, Field
from typing import List, Optional

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.utils_site_curation import merge_sites_with_curation

logger = logging.getLogger(__name__)


class MergeSitesForm(BaseModel):
    """Request model for merging multiple sites"""
    source_site_ids: List[int] = Field(..., description="List of site IDs to merge")
    target_site_id: int = Field(..., description="Target site ID to merge into")
    reason: Optional[str] = Field("Duplicate sites merged", description="Reason for merging")
    user_id: int = Field(..., description="ID of the user performing the merge")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "source_site_ids": [1002, 1003, 1004],
                "target_site_id": 1001,
                "reason": "Consolidating duplicate Mayo Clinic entries",
                "user_id": 123
            }
        }
    }


async def handler(form: MergeSitesForm, db: DBSession):
    """Merge multiple sites into one target site"""
    try:
        # Validate input
        if form.target_site_id in form.source_site_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Target site cannot be in the list of source sites",
                data=None
            )
        
        if len(form.source_site_ids) == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="At least one source site must be provided",
                data=None
            )
        
        # Call the utility function
        result = await merge_sites_with_curation(
            source_site_ids=form.source_site_ids,
            target_site_id=form.target_site_id,
            reason=form.reason,
            merged_by=form.user_id
        )
        
        if result["success"]:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "target_site_id": result["target_site_id"],
                    "target_kitsa_id": result["target_kitsa_id"],
                    "merged_count": result["merged_count"],
                    "errors": result.get("errors", [])
                }
            )
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result["error"],
                data=None
            )
            
    except Exception as e:
        logger.error(f"Error merging sites: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error merging sites: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = MergeSitesForm(
        source_site_ids=[124, 125, 126],
        target_site_id=123,
        reason="Consolidating duplicate entries",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)