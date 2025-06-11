import logging
from pydantic import BaseModel, Field
from typing import Optional

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.utils.utils_site_curation   import rename_site_with_curation

logger = logging.getLogger(__name__)


class RenameSiteForm(BaseModel):
    """Request model for renaming a site"""
    site_id: int = Field(..., description="ID of the site to rename")
    new_name: str = Field(..., description="New name for the site")
    reason: Optional[str] = Field("Site information updated", description="Reason for the change")
    user_id: int = Field(..., description="ID of the user performing the rename")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1001,
                "new_name": "Mayo Clinic - Rochester Campus",
                "reason": "Standardizing campus names",
                "user_id": 123
            }
        }
    }


async def handler(form: RenameSiteForm, db: DBSession):
    """Rename a site and update its name history"""
    try:
        # Call the utility function
        result = await rename_site_with_curation(
            site_id=form.site_id,
            new_name=form.new_name,
            reason=form.reason,
            changed_by=form.user_id
        )
        
        if result["success"]:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=result["message"],
                data={
                    "site_id": result["site_id"],
                    "kitsa_id": result["kitsa_id"],
                    "new_name": result["new_name"],
                    "previous_name": result["previous_name"]
                }
            )
        else:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=result["error"],
                data=None
            )
            
    except Exception as e:
        logger.error(f"Error renaming site: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error renaming site: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = RenameSiteForm(
        site_id=123,
        new_name="Updated Site Name",
        reason="Correcting site name",
        user_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)