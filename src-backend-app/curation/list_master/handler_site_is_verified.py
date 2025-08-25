import logging
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException


from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 

# Import the necessary models

from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class SiteIsVerifiedRequest(BaseModel):
    """Request model for retrieving site is verified"""
    site_id: int = Field(..., description="The site id of the site to retrieve is verified for")
    is_verified: bool = Field(..., description="The is verified to retrieve")
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1,
                "is_verified": True
            }
        }
    }
    
    
    
async def handler(request: SiteIsVerifiedRequest, db: DBSession):
    """Update is verified for a site"""
    try:
        is_verified = request.is_verified
        site_id = request.site_id
        
        stmt = select(KitsaSite).where(KitsaSite.id == site_id)
        result = await db.execute(stmt)
        site = result.scalar_one_or_none()
        
        if not site:
            raise HTTPException(status_code=404, detail="Site not found")
        
        site.is_verified = is_verified
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Is verified updated successfully",
            data=site.is_verified
        )
        
    except Exception as e:
        logger.error(f"Error updating is verified: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update is verified",
            data=None
        )
        
        
        



if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteIsVerifiedRequest(
        site_id=4,
        is_verified=False
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    
    
    
    
    
    