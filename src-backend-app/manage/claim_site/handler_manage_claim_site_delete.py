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
    claim_site_id: int = Field(..., description="Claim site ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "claim_site_id": 789
            }
        }
    }


class DeleteClaimSiteResponse(BaseModel):
    """Response model for deleting a claim site"""
    deleted_claim_site_id: int = Field(..., description="ID of the deleted claim site")
    message: str = Field(..., description="Success message")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "deleted_claim_site_id": 789,
                "message": "Claim site deleted successfully"
            }
        }
    }


async def handler(form: DeleteClaimSiteForm, db: DBSession):
    """
    Delete a claim site request
    
    Args:
        form: DeleteClaimSiteForm containing claim_site_id
        db: Database session
        
    Returns:
        StandardResponse with success/error status
    """
    try:
        logger.info(f"Attempting to delete claim site with ID: {form.claim_site_id}")
        
        # Find the claim site to delete
        query = select(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        )
        
        result = await db.execute(query)
        claim_site = result.scalar_one_or_none()
        
        if not claim_site:
            logger.warning(f"Claim site not found with ID: {form.claim_site_id}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Claim site not found",
                data=None
            )
        
        # Store the ID before deletion
        deleted_id = claim_site.id
        
        # Delete the claim site
        delete_query = delete(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        )
        
        await db.execute(delete_query)
        await db.commit()
        
        logger.info(f"Successfully deleted claim site with ID: {deleted_id}")
        
        response_data = DeleteClaimSiteResponse(
            deleted_claim_site_id=deleted_id,
            message="Claim site deleted successfully"
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site deleted successfully",
            data=response_data.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error deleting claim site: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to delete claim site",
            data=None
        )


# Test handler block for local testing
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = DeleteClaimSiteForm(
        claim_site_id=1 
    )
    
    # Run the test
    result = test_handler(handler, form, stage='dev')
    print(result)
