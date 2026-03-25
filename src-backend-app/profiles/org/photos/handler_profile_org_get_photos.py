import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import and_, asc, desc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class OrgPhotosListRequest(BaseModel):
    """Organization photos list request model"""
    profile_id: str = Field(..., description="Organization profile_id (URL slug)")
    user_id: Optional[int] = Field(None, description="User ID of the caller - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active org ID of the caller - Added by system")


class OrgPhotoInfo(BaseModel):
    """Organization photo information model"""
    photo_id: int
    title: str
    description: Optional[str]
    url: str
    thumbnail_url: Optional[str]
    medium_url: Optional[str]
    is_primary: bool
    source: Optional[str]
    upload_date: str
    file_metadata: Optional[Dict[str, Any]]


class OrgPhotosListResponse(BaseModel):
    """Organization photos list response model"""
    org_id: int
    org_uq_id: str
    photos: List[OrgPhotoInfo]
    total_count: int


async def handler(request: OrgPhotosListRequest, db: DBSession):
    """
    List all photos for an organization by profile_id
    """
    try:
        profile_id = request.profile_id
        
        # Validate organization exists by profile_id
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        organization = org_result.scalars().first()
        
        if not organization:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with profile_id '{profile_id}' not found",
                data={"profile_id": profile_id, "error": "ORG_NOT_FOUND"}
            )

        # Enforce visibility: if profile is private, only org members and Kitsa admins may view it
        if not organization.is_profile_visible:
            is_org_member = request.active_org_id == organization.id
            if not is_org_member:
                is_kitsa_admin = (
                    request.user_id is not None and
                    await check_kitsa_admin_superadmin(request.user_id, db)
                )
                if not is_kitsa_admin:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Organization with profile_id '{profile_id}' not found",
                        data={"profile_id": profile_id, "error": "ORG_NOT_FOUND"}
                    )

        org_id = organization.id
        
        # Build photos query
        photos_query = select(OrganizationMedia).where(
            and_(
                OrganizationMedia.org_id == org_id,
                OrganizationMedia.media_type == MediaType.PHOTO
            )
        )
        
        # Order by primary first, then by media_order ascending
        photos_query = photos_query.order_by(
            desc(OrganizationMedia.is_primary),
            asc(OrganizationMedia.media_order)
        )
        
        photos_result = await db.execute(photos_query)
        photos = photos_result.scalars().all()
        
        # Convert to response format
        photo_infos = []
        
        for photo in photos:
            photo_info = OrgPhotoInfo(
                photo_id=photo.media_order,
                title=photo.title or "Untitled Photo",
                description=photo.description,
                url=settings.s3_key_to_datastore_url(photo.url) if photo.url else None,
                thumbnail_url=settings.s3_key_to_datastore_url(photo.thumbnail_url) if photo.thumbnail_url else None,
                medium_url=settings.s3_key_to_datastore_url(photo.medium_url) if photo.medium_url else None,
                is_primary=photo.is_primary or False,
                source=photo.source,
                upload_date=photo.source_timestamp.isoformat() if photo.source_timestamp else None,
                file_metadata=photo.file_metadata
            )
            photo_infos.append(photo_info)
        
        # Create response
        response = OrgPhotosListResponse(
            org_id=org_id,
            org_uq_id=organization.org_uq_id,
            photos=photo_infos,
            total_count=len(photo_infos)
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved {len(photo_infos)} photos for organization",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error listing organization photos: {str(dbe)}")
        profile_id = request.profile_id if hasattr(request, 'profile_id') else 'unknown'
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving photos",
            data={"profile_id": profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        logger.error(f"Unexpected error listing organization photos: {str(e)}")
        profile_id = request.profile_id if hasattr(request, 'profile_id') else 'unknown'
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving organization photos",
            data={"profile_id": profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test listing photos
    list_request = OrgPhotosListRequest(
        profile_id="test-org-profile"
    )
    
    print("🧪 Testing Organization Photos List Handler")
    print("=" * 50)
    result = test_handler(handler, list_request, stage='dev')
    print(result)
