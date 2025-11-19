import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization

logger = logging.getLogger(__name__)


class OrgProfileIdRequest(BaseModel):
    """Request model for getting organization profile ID"""
    org_id: int = Field(..., description="Organization ID to get profile ID for")

    model_config = {
        "json_schema_extra": {
            "example": {
                "org_id": 123
            }
        }
    }


class OrgProfileIdResponse(BaseModel):
    """Response model for organization profile ID"""
    org_id: int = Field(..., description="The requested organization ID")
    profile_id: str = Field(..., description="The organization's profile ID")
    org_uq_id: str = Field(..., description="The organization's unique ID")


async def handler(request: OrgProfileIdRequest, db: DBSession):
    """
    Handler to get organization profile_id from org_id
    
    Args:
        request: OrgProfileIdRequest containing org_id
        db: Database session
        
    Returns:
        StandardResponse containing the profile_id and org_uq_id
        
    Raises:
        HTTPException: If organization is not found
    """
    try:
        # Query to get profile_id and org_uq_id from org_id
        query = select(
            Organization.id,
            Organization.profile_id,
            Organization.org_uq_id
        ).where(
            Organization.id == request.org_id
        )
        
        result = await db.execute(query)
        org_data = result.first()
        
        if not org_data:
            logger.warning(f"Organization not found for org_id: {request.org_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization not found for org_id: {request.org_id}"
            )
        
        # Create response data
        response_data = OrgProfileIdResponse(
            org_id=org_data.id,
            profile_id=org_data.profile_id,
            org_uq_id=org_data.org_uq_id
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization profile ID retrieved successfully",
            data=response_data.model_dump()
        )
        
    except HTTPException as he:
        # Re-raise HTTP exceptions
        raise he
    except Exception as e:
        logger.error(f"Error retrieving organization profile ID for org_id {request.org_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving organization profile ID: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = OrgProfileIdRequest(org_id=1)
    
    result = test_handler(handler, request, stage='dev')
    print(result)
