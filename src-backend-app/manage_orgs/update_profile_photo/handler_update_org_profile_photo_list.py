import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class OrgProfilePhotosListRequest(BaseModel):
    """Organization profile photo request model"""
    profile_id: str = Field(..., description="Organization profile_id (URL slug)")


class OrgProfilePhotoInfo(BaseModel):
    """Organization profile photo information model"""
    original_url: Optional[str]
    thumbnail_url: Optional[str]
    medium_url: Optional[str]
    has_profile_photo: bool


class OrgProfilePhotosListResponse(BaseModel):
    """Organization profile photo response model"""
    org_id: int
    org_uq_id: str
    profile_id: str
    name: str
    profile_photo: OrgProfilePhotoInfo


async def handler(request: OrgProfilePhotosListRequest, db: DBSession):
    """
    Get organization profile photo by profile_id
    """
    try:
        profile_id = request.profile_id
        
        # Get organization by profile_id
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        organization = org_result.scalars().first()
        
        if not organization:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with profile_id '{profile_id}' not found",
                data={"profile_id": profile_id, "error": "ORG_NOT_FOUND"}
            )
        
        # Extract profile photo URLs and convert S3 keys to full URLs
        original_url = None
        thumbnail_url = None
        medium_url = None
        
        if organization.profile_photo_original_url:
            original_url = settings.s3_key_to_datastore_url(organization.profile_photo_original_url)
        
        if organization.profile_photo_thumbnail_url:
            thumbnail_url = settings.s3_key_to_datastore_url(organization.profile_photo_thumbnail_url)
            
        if organization.profile_photo_medium_url:
            medium_url = settings.s3_key_to_datastore_url(organization.profile_photo_medium_url)
        
        # Check if organization has any profile photo
        has_profile_photo = any([
            organization.profile_photo_original_url,
            organization.profile_photo_thumbnail_url,
            organization.profile_photo_medium_url
        ])
        
        # Create profile photo info
        profile_photo_info = OrgProfilePhotoInfo(
            original_url=original_url,
            thumbnail_url=thumbnail_url,
            medium_url=medium_url,
            has_profile_photo=has_profile_photo
        )
        
        # Create response
        response = OrgProfilePhotosListResponse(
            org_id=organization.id,
            org_uq_id=organization.org_uq_id,
            profile_id=organization.profile_id,
            name=organization.name,
            profile_photo=profile_photo_info
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved profile photo for organization '{organization.name}'",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving organization profile photo: {str(dbe)}")
        profile_id = request.profile_id if hasattr(request, 'profile_id') else 'unknown'
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving profile photo",
            data={"profile_id": profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        logger.error(f"Unexpected error retrieving organization profile photo: {str(e)}")
        profile_id = request.profile_id if hasattr(request, 'profile_id') else 'unknown'
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving organization profile photo",
            data={"profile_id": profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test getting profile photo
    profile_request = OrgProfilePhotosListRequest(
        profile_id="12046fb6-88e4-421d-bb49-14fa61bee962"
    )
    
    print("🧪 Testing Organization Profile Photo Handler")
    print("=" * 50)
    result = test_handler(handler, profile_request, stage='dev')
    print(result)