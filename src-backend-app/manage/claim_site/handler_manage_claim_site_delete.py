import logging
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class DeleteClaimSiteForm(BaseModel):
    """Request model for deleting a claim site"""
    claim_site_id  : int = Field(..., description="Claim site ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "claim_site_id": 789
            }
        }
    }

async def handler(form: DeleteClaimSiteForm, db: DBSession):
    try:
        # Find the claim site to delete
        query = select(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        )
        
        result = await db.execute(query)
        claim_site = result.scalar_one_or_none()
        
        if not claim_site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Claim site not found",
                data=None
            )
        
        # Delete the claim site
        delete_query = delete(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        )
        
        await db.execute(delete_query)
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site deleted successfully",
            data=None
        )
        
    except Exception as e:
        logger.error(f"Error deleting claim site: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to delete claim site",
            data=None
        )
