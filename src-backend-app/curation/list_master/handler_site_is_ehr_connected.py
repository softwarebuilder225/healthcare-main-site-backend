import logging
from pydantic import BaseModel, Field
from fastapi import HTTPException
from sqlalchemy import select

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 

# Import the necessary models
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class SiteIsEhrConnectedRequest(BaseModel):
    """Request model for retrieving site is ehr connected"""
    site_id: int = Field(..., description="The site id of the site to retrieve is ehr connected for")
    is_ehr_connected: bool = Field(..., description="The is ehr connected to retrieve")
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1,
                "is_ehr_connected": True
            }
        }
    }
    
    
    
async def handler(request: SiteIsEhrConnectedRequest, db: DBSession):
    """Update is ehr connected for a site"""
    try:
        is_ehr_connected = request.is_ehr_connected
        site_id = request.site_id
        
        stmt = select(KitsaSite).where(KitsaSite.id == site_id)
        result = await db.execute(stmt)
        site = result.scalar_one_or_none()
        
        if not site:
            raise HTTPException(status_code=404, detail="Site not found")
        
        site.is_ehr_connected = is_ehr_connected
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Is ehr connected updated successfully",
            data=site.is_ehr_connected
        )
        
    except Exception as e:
        logger.error(f"Error updating is ehr connected: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update is ehr connected",
            data=None
        )
        


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteIsEhrConnectedRequest(
        site_id=4,
        is_ehr_connected=False
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    
    
    
    
    
    