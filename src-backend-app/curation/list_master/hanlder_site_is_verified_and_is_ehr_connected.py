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



class SiteIsVerifiedAndEHRConnectedRequest(BaseModel):
    """Request model for updating site verification and EHR connection status"""
    site_id: int = Field(..., description="The site ID to update", gt=0)
    is_verified: bool | None = Field(None, description="The verification status to set")
    is_ehr_connected: bool | None = Field(None, description="The EHR connection status to set")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 1,
                "is_verified": True,
                "is_ehr_connected": True
            }
        }
    }


async def handler(request: SiteIsVerifiedAndEHRConnectedRequest, db: DBSession) -> StandardResponse:
    """Update verification and/or EHR connection status for a site"""
    try:
        # Validate at least one field is provided
        if request.is_verified is None and request.is_ehr_connected is None:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="At least one of is_verified or is_ehr_connected must be provided",
                data=None
            )
        
        # Fetch the site
        stmt = select(KitsaSite).where(KitsaSite.id == request.site_id)
        result = await db.execute(stmt)
        site = result.scalar_one_or_none()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with ID {request.site_id} not found",
                data=None
            )
        
        # Track updated fields for response message
        updated_fields = []
        
        # Update fields only if they are provided and different from current values
        if request.is_verified is not None and site.is_verified != request.is_verified:
            site.is_verified = request.is_verified
            updated_fields.append("is_verified")
        
        if request.is_ehr_connected is not None and site.is_ehr_connected != request.is_ehr_connected:
            site.is_ehr_connected = request.is_ehr_connected
            updated_fields.append("is_ehr_connected")
        
        # If no fields were actually updated
        if not updated_fields:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes needed - values already match",
                data={
                    "is_verified": site.is_verified,
                    "is_ehr_connected": site.is_ehr_connected
                }
            )
        
        # Commit changes
        await db.commit()
        
        message = f"{' and '.join(updated_fields)} updated successfully"
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data={
                "is_verified": site.is_verified,
                "is_ehr_connected": site.is_ehr_connected
            }
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site {request.site_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update site",
            data=None
        )
    



if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SiteIsVerifiedAndEHRConnectedRequest(
        site_id=4,
        is_verified=False,
        is_ehr_connected=False
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    
    
    
    
    
    