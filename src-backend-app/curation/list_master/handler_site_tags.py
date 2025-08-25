import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 

# Import the necessary models
from common.sqlalchemy_models.sites.curation import SiteCurationMaster


logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


    
class SiteTagsRequest(BaseModel):
    """Request model for retrieving site tags"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site to retrieve tags for")
    tags: List[str] = Field(..., description="The tags to retrieve")
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "tags": ["tag1", "tag2"]
            }
        }
    }
    
    
        
        
async def handler(request: SiteTagsRequest, db: DBSession):
    """Update tags for a site"""
    try:
        tags = request.tags
        kitsa_id = request.kitsa_id
        
        stmt = select(SiteCurationMaster).where(SiteCurationMaster.kitsa_id == kitsa_id)
        result = await db.execute(stmt)
        site = result.scalar_one_or_none()
        
        if not site:
            raise HTTPException(status_code=404, detail="Site not found")
        
        site.tags = tags
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Tags updated successfully",
            data=site.tags
        )
        
    except Exception as e:
        logger.error(f"Error updating tags: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update tags",
            data=None
        )
        



if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteTagsRequest(
        kitsa_id="KS-129AA34F",
        tags=["tag1"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
