import logging
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from sqlalchemy import select, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class DeleteRegisterSiteForm(BaseModel):
    """Request model for deleting a register site"""
    request_id: int = Field(..., description="Register site request ID to delete")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "request_id": 789
            }
        }
    }


class DeleteRegisterSiteResponse(BaseModel):
    """Response model for deleting a register site"""
    deleted_request_id: int = Field(..., description="ID of the deleted register site request")
    message: str = Field(..., description="Success message")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "deleted_request_id": 789,
                "message": "Register site request deleted successfully"
            }
        }
    }


async def handler(form: DeleteRegisterSiteForm, db: DBSession):
    """
    Delete a register site request
    
    Args:
        form: DeleteRegisterSiteForm containing request_id
        db: Database session
        
    Returns:
        StandardResponse with success/error status
    """
    try:
        logger.info(f"Attempting to delete register site request with ID: {form.request_id}")
        
        # Find the register site request to delete
        query = select(RegisterSiteRequest).where(
            RegisterSiteRequest.id == form.request_id
        )
        
        result = await db.execute(query)
        register_site = result.scalar_one_or_none()
        
        if not register_site:
            logger.warning(f"Register site request not found with ID: {form.request_id}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Register site request not found",
                data=None
            )
        
        # Store the ID before deletion
        deleted_id = register_site.id
        
        # Delete the register site request
        delete_query = delete(RegisterSiteRequest).where(
            RegisterSiteRequest.id == form.request_id
        )
        
        await db.execute(delete_query)
        await db.commit()
        
        logger.info(f"Successfully deleted register site request with ID: {deleted_id}")
        
        response_data = DeleteRegisterSiteResponse(
            deleted_request_id=deleted_id,
            message="Register site request deleted successfully"
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Register site request deleted successfully",
            data=response_data.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error deleting register site request: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to delete register site request",
            data=None
        )


# Test handler block for local testing
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = DeleteRegisterSiteForm(
        request_id=1
    )
    
    # Run the test
    result = test_handler(handler, form, stage='dev')
    print(result)