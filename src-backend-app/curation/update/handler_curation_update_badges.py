import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)


class SiteIsVerifiedAndEHRConnectedRequest(BaseModel):
    """Request model for updating site verification and EHR connection status"""
    profile_id: str = Field(..., description="The profile ID of the site to update")
    is_verified: Optional[bool] = Field(None, description="The verification status to set")
    is_ehr_connected: Optional[bool] = Field(None, description="The EHR connection status to set")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "mayo-clinic-rochester-mn",
                "is_verified": True,
                "is_ehr_connected": True
            }
        }
    }


class BadgeUpdateResponse(BaseModel):
    """Response model for badge updates"""
    profile_id: str = Field(..., description="Profile ID of the site that was updated")
    is_verified: Optional[bool] = Field(None, description="Current verification status")
    is_ehr_connected: Optional[bool] = Field(None, description="Current EHR connection status")
    updated_fields: list[str] = Field(default_factory=list, description="List of fields that were updated")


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
        
        # Build update dictionary with only provided fields
        update_data = {}
        updated_fields = []
        
        if request.is_verified is not None:
            update_data['is_verified'] = request.is_verified
            updated_fields.append("is_verified")
        
        if request.is_ehr_connected is not None:
            update_data['is_ehr_connected'] = request.is_ehr_connected
            updated_fields.append("is_ehr_connected")
        
        # Perform the update
        result = await db.execute(
            update(KitsaSite)
            .where(KitsaSite.profile_id == request.profile_id)
            .values(**update_data)
        )
        
        # Check if any rows were affected (site exists)
        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {request.profile_id} not found",
                data=None
            )
        
        await db.commit()
        
        message = f"{' and '.join(updated_fields)} updated successfully"
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=BadgeUpdateResponse(
                profile_id=request.profile_id,
                is_verified=request.is_verified,
                is_ehr_connected=request.is_ehr_connected,
                updated_fields=updated_fields
            ).model_dump()
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site {request.profile_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to update site: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = SiteIsVerifiedAndEHRConnectedRequest(
        profile_id="mayo-clinic-rochester-mn",
        is_verified=True,
        is_ehr_connected=True
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
    
    
    
    
    
    
    