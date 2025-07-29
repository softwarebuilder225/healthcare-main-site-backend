import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest, RequestSiteStatus

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class ApproveClaimSiteForm(BaseModel):
    """Request model for approving a claim site"""
    claim_site_id         : int = Field(..., description="Claim site ID to approve")

    model_config = {
        "json_schema_extra": {
            "example": {
                "claim_site_id": 123,
            }
        }
    }


async def handler(form: ApproveClaimSiteForm, db: DBSession):
    try:
        ################################# This logic is not complete. #################################
        
        # Find the claim site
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
        
        # Prepare update data (only include fields that are provided)
        update_data = {}
        update_data["status"] = RequestSiteStatus.VERIFIED
        
        # Update the claim site
        update_query = update(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        ).values(**update_data)
        
        await db.execute(update_query)
        await db.commit()
        
        # Refresh the claim site to get updated data
        await db.refresh(claim_site)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site approved successfully",
            data=None
        )
        
    except Exception as e:
        logger.error(f"Error approving claim site: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to approve claim site",
            data=None
        )
