import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteMedia
from common.sqlalchemy_models.sites.enums import MediaType

# Set up logging
logger = logging.getLogger(__name__)


class SitePhotoSetPrimaryRequest(BaseModel):
    """Site photo set primary request model"""
    profile_id: str = Field(..., description="Site profile ID")
    photo_id: int = Field(..., description="Photo ID (1-10) to set as primary")


async def handler(request: SitePhotoSetPrimaryRequest, db: DBSession):
    """
    Set a site photo as primary (unset all others)
    """
    try:
        profile_id = request.profile_id
        photo_id = request.photo_id
        
        # Validate photo_id range (1-10)
        if not (1 <= photo_id <= 10):
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Photo ID must be between 1 and 10, got {photo_id}",
                data={"profile_id": profile_id, "photo_id": photo_id, "error": "INVALID_PHOTO_ID"}
            )
        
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
        
        # Find the specific photo by media_order (which stores photo_id 1-10)
        photo_query = select(SiteMedia).where(
            and_(
                SiteMedia.media_order == photo_id,
                SiteMedia.site_id == site.id,
                SiteMedia.media_type == MediaType.PHOTO
            )
        )
        photo_result = await db.execute(photo_query)
        photo = photo_result.scalars().first()
        
        if not photo:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Photo with ID {photo_id} not found for this site",
                data={"profile_id": profile_id, "photo_id": photo_id, "error": "PHOTO_NOT_FOUND"}
            )
        
        # Check if already primary
        if photo.is_primary:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message=f"Photo {photo_id} is already the primary photo",
                data={
                    "profile_id": profile_id,
                    "site_id": site.id,
                    "photo_id": photo_id,
                    "media_order": photo.media_order,
                    "already_primary": True
                }
            )
        
        # Unset all existing primary photos for this site
        await db.execute(
            update(SiteMedia)
            .where(
                and_(
                    SiteMedia.site_id == site.id,
                    SiteMedia.media_type == MediaType.PHOTO,
                    SiteMedia.is_primary == True
                )
            )
            .values(is_primary=False)
        )
        
        # Set the specified photo as primary
        await db.execute(
            update(SiteMedia)
            .where(SiteMedia.id == photo.id)
            .values(is_primary=True)
        )
        
        await db.commit()
        logger.info(f"Successfully set photo {photo_id} (media_order {photo.media_order}) as primary for site {profile_id}")
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Photo {photo_id} set as primary successfully",
            data={
                "profile_id": profile_id,
                "site_id": site.id,
                "photo_id": photo_id,
                "media_order": photo.media_order,
                "is_primary": True,
                "urls": {
                    "original": photo.url,
                    "thumbnail": photo.thumbnail_url,
                    "medium": photo.medium_url
                } if photo.url else None
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error setting site photo as primary: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while setting photo as primary",
            data={"profile_id": request.profile_id, "photo_id": request.photo_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error setting site photo as primary: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred setting the photo as primary",
            data={"profile_id": request.profile_id, "photo_id": request.photo_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test setting a photo as primary
    set_primary_request = SitePhotoSetPrimaryRequest(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        photo_id=2  # Set photo with media_order 2 as primary
    )
    
    print("🧪 Testing Site Photo Set Primary Handler")
    print("=" * 50)
    result = test_handler(handler, set_primary_request, stage='dev')
    print(result)

