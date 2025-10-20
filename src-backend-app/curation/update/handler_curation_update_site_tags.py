import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)


class SiteTagsUpdateRequest(BaseModel):
    """Request model for updating site tags"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site to update")
    site_tags: List[str] = Field(..., description="The tags to update for the site")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "site_tags": ["cardiology", "oncology", "research"]
            }
        }
    }


class SiteTagsUpdateResponse(BaseModel):
    """Response model for site tags update"""
    kitsa_id: str = Field(..., description="Kitsa ID of the updated site")
    site_tags: List[str] = Field(..., description="Updated site tags")


async def handler(request: SiteTagsUpdateRequest, db: DBSession) -> StandardResponse:
    """Update site_tags for a KitsaSite record"""
    try:
        # Convert site_tags to lowercase for consistent storage
        site_tags_lower = [tag.lower().strip() for tag in request.site_tags]
        
        # Perform the update
        result = await db.execute(
            update(KitsaSite)
            .where(KitsaSite.kitsa_id == request.kitsa_id)
            .values(site_tags=site_tags_lower)
        )
        
        # Check if any rows were affected (site exists)
        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site not found with Kitsa ID: {request.kitsa_id}",
                data=None
            )
        
        await db.commit()
        
        message = f"Successfully updated site_tags for site {request.kitsa_id}"
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=SiteTagsUpdateResponse(
                kitsa_id=request.kitsa_id,
                site_tags=site_tags_lower
            ).model_dump()
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site {request.kitsa_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to update site tags: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test updating site tags
    request = SiteTagsUpdateRequest(
        kitsa_id="KS-5C498CAE",
        site_tags=["cardiology"]
    )
    
    # Test with empty tags
    request = SiteTagsUpdateRequest(
        kitsa_id="KS-E7673BF8",
        site_tags=["test tags"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
