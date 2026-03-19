import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import and_, asc, desc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class SitePhotosListRequest(BaseModel):
    """Site photos list request model"""
    profile_id: str = Field(..., description="Site profile ID")


class SitePhotoInfo(BaseModel):
    """Site photo information model"""
    id: int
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


class SitePhotosListResponse(BaseModel):
    """Site photos list response model"""
    site_id: int
    profile_id: str
    kitsa_id: str
    photos: List[SitePhotoInfo]
    total_count: int


async def handler(request: SitePhotosListRequest, db: DBSession):
    """
    List all photos for a site
    """
    try:
        profile_id = request.profile_id
        
        # Validate site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {profile_id} not found",
                data={"profile_id": profile_id, "error": "SITE_NOT_FOUND"}
            )
        
        # Build photos query
        photos_query = select(SiteMedia).where(
            and_(
                SiteMedia.site_id == site.id,
                SiteMedia.media_type == MediaType.PHOTO
            )
        )
        
        # Order by primary first, then by creation date descending
        photos_query = photos_query.order_by(
            desc(SiteMedia.is_primary),
            asc(SiteMedia.media_order)
        )
        
        photos_result = await db.execute(photos_query)
        photos = photos_result.scalars().all()
        
        # Convert to response format
        photo_infos = []
        
        for photo in photos:
            photo_info = SitePhotoInfo(
                id=photo.id,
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
        response = SitePhotosListResponse(
            site_id=site.id,
            profile_id=profile_id,
            kitsa_id=site.kitsa_id,
            photos=photo_infos,
            total_count=len(photo_infos)
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Retrieved {len(photo_infos)} photos for site",
            data=response.model_dump()
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error listing site photos: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving photos",
            data={"profile_id": profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        logger.error(f"Unexpected error listing site photos: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving site photos",
            data={"profile_id": profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test listing photos
    list_request = SitePhotosListRequest(
        profile_id="84000231-akdh-phoenix-arizona-49d4a6"
    )
    
    result = test_handler(handler, list_request, stage='dev')
    print(result)