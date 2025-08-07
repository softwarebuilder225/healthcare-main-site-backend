import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException, status

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)


class SiteProfileIdRequest(BaseModel):
    """Request model for getting site profile ID"""
    site_id: int = Field(..., description="Site ID to get profile ID for")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 123
            }
        }
    }


class SiteProfileIdResponse(BaseModel):
    """Response model for site profile ID"""
    site_id: int = Field(..., description="The requested site ID")
    profile_id: str = Field(..., description="The site's profile ID")
    kitsa_id: str = Field(..., description="The site's Kitsa ID")


async def handler(request: SiteProfileIdRequest, db: DBSession):
    """
    Handler to get site profile_id from site_id
    
    Args:
        request: SiteProfileIdRequest containing site_id
        db: Database session
        
    Returns:
        StandardResponse containing the profile_id and kitsa_id
        
    Raises:
        HTTPException: If site is not found
    """
    try:
        # Query to get profile_id and kitsa_id from site_id
        query = select(
            KitsaSite.id,
            KitsaSite.profile_id,
            KitsaSite.kitsa_id
        ).where(
            KitsaSite.id == request.site_id
        )
        
        result = await db.execute(query)
        site_data = result.first()
        
        if not site_data:
            logger.warning(f"Site not found for site_id: {request.site_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site not found for site_id: {request.site_id}"
            )
        
        # Create response data
        response_data = SiteProfileIdResponse(
            site_id=site_data.id,
            profile_id=site_data.profile_id,
            kitsa_id=site_data.kitsa_id
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site profile ID retrieved successfully",
            data=response_data.model_dump()
        )
        
    except HTTPException as he:
        # Re-raise HTTP exceptions
        raise he
    except Exception as e:
        logger.error(f"Error retrieving site profile ID for site_id {request.site_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site profile ID: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = SiteProfileIdRequest(site_id=772)
    
    result = test_handler(handler, request, stage='dev')
    print(result)