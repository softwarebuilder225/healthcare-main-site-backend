import logging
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


class SiteNotesRequest(BaseModel):
    """Request model for retrieving site notes"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site to retrieve notes for")
    notes: str = Field(..., description="The notes to retrieve")
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "notes": "This is a test note"
            }
        }
    }
    
    
    
async def handler(request: SiteNotesRequest, db: DBSession):
    """Update notes for a site"""
    try:
        notes = request.notes
        kitsa_id = request.kitsa_id
        
        stmt = select(SiteCurationMaster).where(SiteCurationMaster.kitsa_id == kitsa_id)
        result = await db.execute(stmt)
        site_curation_master = result.scalar_one_or_none()
        
        if not site_curation_master:
            raise HTTPException(status_code=404, detail="Site not found")
        
        site_curation_master.notes = notes
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Notes updated successfully",
            data=site_curation_master.notes
        )
        
    except Exception as e:
        logger.error(f"Error updating notes: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update notes",
            data=None
        )
        
        
        


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteNotesRequest(
        kitsa_id="KS-129AA34F",
        notes="test note"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    
    
    
    
    
    