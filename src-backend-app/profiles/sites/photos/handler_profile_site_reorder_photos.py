import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.future import select
from sqlalchemy import and_, asc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

settings = get_settings()


class SiteReorderPhotosRequest(BaseModel):
    """Site reorder photos request model"""
    profile_id: Optional[str] =     Field(None, description="Site profile ID")
    photo_ids:  List[int] =         Field(..., description="Ordered list of SiteMedia PKs.")

    @field_validator("photo_ids")
    @classmethod
    def validate_photo_ids(cls, v):
        if not v:
            raise ValueError("photo_ids must not be empty")
        if len(v) != len(set(v)):
            raise ValueError("photo_ids must not contain duplicates")
        return v


async def handler(request: SiteReorderPhotosRequest, db: DBSession):
    """
    Reorder site photos. The position in photo_ids determines the new media_order.
    The first photo in the list is set as primary.
    """
    try:
        profile_id = request.profile_id
        photo_ids = request.photo_ids

        # Fetch the site and all its photos in one go
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()

        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile_id {profile_id} not found",
                data={"profile_id": profile_id, "error": "SITE_NOT_FOUND"}
            )

        photos_query = select(SiteMedia).where(
            and_(
                SiteMedia.site_id == site.id,
                SiteMedia.media_type == MediaType.PHOTO
            )
        )
        photos_result = await db.execute(photos_query)
        photos = photos_result.scalars().all()

        if not photos:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No photos found for this site",
                data={"profile_id": profile_id, "error": "NO_PHOTOS_FOUND"}
            )

        # Check that all provided PKs belong to this site
        existing_ids = {photo.id for photo in photos}
        unknown = set(photo_ids) - existing_ids
        if unknown:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Photo PKs not found for this site: {sorted(unknown)}",
                data={"profile_id": profile_id, "missing_photo_ids": sorted(unknown), "error": "PHOTOS_NOT_FOUND"}
            )
        
        missing = existing_ids - set(photo_ids)
        if missing:
            logger.warning(f"Some photos for site {profile_id} are not included in the reorder list and will lose primary status: {sorted(missing)}")
            return StandardResponse(
                status=ResponseStatus.WARNING,
                message=f"Some photos are not included in the reorder list and will lose primary status: {sorted(missing)}",
                data={"profile_id": profile_id, "missing_photo_ids": sorted(missing), "error": "PHOTOS_NOT_IN_REORDER_LIST"}
            )

        # Build lookup map and apply new order + primary flag
        photo_map = {photo.id: photo for photo in photos}

        for new_order, pk in enumerate(photo_ids, start=1):
            photo = photo_map[pk]
            photo.media_order = new_order
            photo.is_primary = (new_order == 1)

        # Photos not in the list keep their data but lose primary status
        for photo in photos:
            if photo.id not in set(photo_ids):
                photo.is_primary = False

        await db.commit()

        ordered_photos = sorted(
            [photo_map[pk] for pk in photo_ids],
            key=lambda p: p.media_order
        )

        photo_infos = []
        for photo in ordered_photos:
            photo_infos.append({
                "id": photo.id,
                "photo_id": photo.media_order,
                "title": photo.title or "Untitled Photo",
                "description": photo.description,
                "url": settings.s3_key_to_datastore_url(photo.url) if photo.url else None,
                "thumbnail_url": settings.s3_key_to_datastore_url(photo.thumbnail_url) if photo.thumbnail_url else None,
                "medium_url": settings.s3_key_to_datastore_url(photo.medium_url) if photo.medium_url else None,
                "is_primary": photo.is_primary or False,
                "source": photo.source,
                "upload_date": photo.source_timestamp.isoformat() if photo.source_timestamp else None,
                "file_metadata": photo.file_metadata,
            })

        logger.info(f"Successfully reordered {len(photo_ids)} photos for site {profile_id}.")

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Photos reordered successfully",
            data={
                "site_id": site.id,
                "profile_id": profile_id,
                "kitsa_id": site.kitsa_id,
                "photos": photo_infos,
                "total_count": len(photo_infos)
            }
        )

    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error reordering site photos: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while reordering photos",
            data={"profile_id": request.profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error reordering site photos: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while reordering photos",
            data={"profile_id": request.profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    reorder_request = SiteReorderPhotosRequest(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        photo_ids=[42, 37, 55]  # PKs in desired order; first becomes primary
    )

    print("🧪 Testing Site Photo Reorder Handler")
    print("=" * 50)
    result = test_handler(handler, reorder_request, stage='dev')
    print(result)
