import logging
from typing import List
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import and_, update, asc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.media.storage import S3MediaStorage
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class SitePhotoDeleteRequest(BaseModel):
    """Site photo delete request model"""
    profile_id: str = Field(..., description="Site profile ID")
    photo_id: int = Field(..., description="Photo ID to delete")


class SitePhotosDeleteAllRequest(BaseModel):
    """Delete all site photos request model"""
    profile_id: str = Field(..., description="Site profile ID")


async def handler(request: SitePhotoDeleteRequest, db: DBSession):
    """
    Delete site photo and clean up S3 files
    """
    try:
        profile_id = request.profile_id
        photo_id = request.photo_id
        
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
        
        # Get the media_order (photo slot 1-10) from the database record
        media_order = photo.media_order
        
        # Check if this is the primary photo (need to auto-promote another if so)
        was_primary = photo.is_primary or False
        
        # Store photo ID before deletion (for query exclusion)
        deleted_photo_id = photo.id
        
        # Find all S3 objects for this photo slot (media_order)
        storage = S3MediaStorage()
        access_level = "public"  # Site photos are always public
        site_profile_prefix = f"{access_level}/site_profile/{site.kitsa_id}/"
        all_site_objects = storage.list_objects(site_profile_prefix)
        
        # Filter objects for this specific media_order (photo slot)
        objects_to_delete = []
        for obj_key in all_site_objects:
            if obj_key.startswith(site_profile_prefix):
                # Get the part after the site_profile_prefix
                suffix = obj_key[len(site_profile_prefix):]
                path_parts = suffix.split('/')
                
                # Expected structure: {photo_id}/{upload_key}/photo_*.webp
                if len(path_parts) >= 2:
                    try:
                        obj_photo_id = int(path_parts[0])
                        if obj_photo_id == media_order:
                            objects_to_delete.append(obj_key)
                    except (ValueError, IndexError):
                        continue
        
        # Delete photo record from database
        await db.delete(photo)
        
        # If this was the primary photo, auto-promote the first remaining photo
        new_primary_photo_id = None
        if was_primary:
            # Find remaining photos ordered by media_order (exclude the one being deleted)
            remaining_photos_query = select(SiteMedia).where(
                and_(
                    SiteMedia.site_id == site.id,
                    SiteMedia.media_type == MediaType.PHOTO,
                    SiteMedia.id != deleted_photo_id  # Exclude the photo we're deleting
                )
            ).order_by(asc(SiteMedia.media_order))
            
            remaining_photos_result = await db.execute(remaining_photos_query)
            remaining_photos = remaining_photos_result.scalars().all()
            
            if remaining_photos:
                # First, unset any existing primaries (defensive: handles edge case of multiple primaries)
                await db.execute(
                    update(SiteMedia)
                    .where(
                        and_(
                            SiteMedia.site_id == site.id,
                            SiteMedia.media_type == MediaType.PHOTO,
                            SiteMedia.id != deleted_photo_id,
                            SiteMedia.is_primary == True
                        )
                    )
                    .values(is_primary=False)
                )
                
                # Then promote the first remaining photo to primary
                new_primary = remaining_photos[0]
                await db.execute(
                    update(SiteMedia)
                    .where(SiteMedia.id == new_primary.id)
                    .values(is_primary=True)
                )
                new_primary_photo_id = new_primary.media_order
                logger.info(f"Auto-promoted photo {new_primary_photo_id} (media_order {new_primary_photo_id}) to primary after deleting primary photo {photo_id}")
            else:
                logger.info(f"Deleted primary photo {photo_id}, but no remaining photos to promote")
        
        await db.commit()
        logger.info(f"Successfully deleted photo {photo_id} from database for site {profile_id}")
        
        # Independent S3 cleanup
        s3_deletion_success = True
        s3_error_details = None
        
        if objects_to_delete:
            try:
                logger.info(f"Deleting {len(objects_to_delete)} S3 objects for photo {photo_id}")
                storage.delete_objects(objects_to_delete)
                logger.info(f"Successfully deleted {len(objects_to_delete)} S3 objects")
            except Exception as s3_error:
                s3_deletion_success = False
                s3_error_details = str(s3_error)
                logger.error(f"Failed to delete S3 objects: {s3_error}")
        else:
            logger.info(f"No S3 objects found to delete for photo {photo_id} (media_order: {media_order})")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site photo deleted successfully",
            data={
                "profile_id": profile_id,
                "site_id": site.id,
                "photo_id": photo_id,
                "media_order": media_order,
                "was_primary": was_primary,
                "new_primary_photo_id": new_primary_photo_id,
                "database_deleted": True,
                "s3_objects_found": len(objects_to_delete),
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting site photo: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting photo",
            data={"profile_id": profile_id, "photo_id": photo_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting site photo: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred deleting the site photo",
            data={"profile_id": profile_id, "photo_id": photo_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


async def delete_all_site_photos_handler(request: SitePhotosDeleteAllRequest, db: DBSession):
    """
    Delete all site photos and clean up S3 files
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
        
        # Get all photos for the site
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
                status=ResponseStatus.SUCCESS,
                message="No photos to delete",
                data={"profile_id": profile_id, "deleted_photos_count": 0, "deleted_objects_count": 0}
            )
        
        # Get all S3 objects for this site
        access_level = "public"  # Site photos are always public
        site_prefix = f"{access_level}/site_profile/{site.kitsa_id}/"
        storage2 = S3MediaStorage()
        all_objects = storage2.list_objects(site_prefix)
        
        # Delete all photo records from database
        for photo in photos:
            await db.delete(photo)
        
        await db.commit()
        logger.info(f"Successfully deleted {len(photos)} photos from database for site {profile_id}")
        
        # Independent S3 cleanup
        s3_deletion_success = True
        s3_error_details = None
        
        if all_objects:
            try:
                logger.info(f"Deleting {len(all_objects)} S3 objects for site {profile_id}")
                storage2.delete_objects(all_objects)
                logger.info(f"Successfully deleted {len(all_objects)} S3 objects")
            except Exception as s3_error:
                s3_deletion_success = False
                s3_error_details = str(s3_error)
                logger.error(f"Failed to delete S3 objects: {s3_error}")
        else:
            logger.info(f"No S3 objects found to delete for site {profile_id}")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="All site photos deleted successfully",
            data={
                "profile_id": profile_id,
                "site_id": site.id,
                "deleted_photos_count": len(photos),
                "database_deleted": True,
                "s3_objects_found": len(all_objects),
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting all site photos: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting photos",
            data={"profile_id": profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting all site photos: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred deleting the site photos",
            data={"profile_id": profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test deleting a specific photo
    delete_request = SitePhotoDeleteRequest(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        photo_id=46  # Use actual photo ID from the list
    )
    
    # print("🧪 Testing Site Photo Delete Handler")
    # print("=" * 50)
    # result = test_handler(handler, delete_request, stage='dev')
    # print(result)
    
    print("\n🧪 Testing Delete All Site Photos Handler")
    print("=" * 50)
    delete_all_request = SitePhotosDeleteAllRequest(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195"
    )
    result2 = test_handler(delete_all_site_photos_handler, delete_all_request, stage='dev')
    print(result2)