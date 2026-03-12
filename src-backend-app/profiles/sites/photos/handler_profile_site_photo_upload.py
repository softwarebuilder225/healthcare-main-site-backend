import logging
from typing import List, Optional, Dict
from fastapi import HTTPException, status, UploadFile, Form, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.future import select
from sqlalchemy import and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, SiteMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.media.uploader import MediaUploader, MediaUploadRequest
from common.media.storage import DataStoreBucketStorage
from common.media.s3_paths import get_s3_paths
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

# Custom dependency to parse multipart form data for site photo uploads
async def parse_site_photo_upload_form(request: Request) -> 'SitePhotoUploadForm':
    """
    Custom dependency to parse multipart form data for site photo uploads.
    Handles the complex nested structure: photos[1][file], photos[1][title], etc.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract profile_id
        profile_id = form_data.get("profile_id")
        if not profile_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="profile_id is required"
            )
        
        # Parse photos from form data
        photos_dict = {}
        
        # Find all photo entries by looking for keys that start with "photos["
        photo_keys = [key for key in form_data.keys() if key.startswith("photos[")]
        
        # Group by photo_id (extract number from photos[N])
        photo_ids = set()
        for key in photo_keys:
            # Extract photo_id from "photos[N][field]"
            if "[" in key and "]" in key:
                try:
                    photo_id_str = key.split("[")[1].split("]")[0]
                    photo_id = int(photo_id_str)
                    photo_ids.add(photo_id)
                except (ValueError, IndexError):
                    continue
        
        # Process each photo_id
        for photo_id in photo_ids:
            # Get file
            file_key = f"photos[{photo_id}][file]"
            file = form_data.get(file_key)
            
            if not file or not hasattr(file, 'filename'):
                continue  # Skip if no file for this photo_id
            
            # Get other fields
            title_key = f"photos[{photo_id}][title]"
            description_key = f"photos[{photo_id}][description]"
            is_primary_key = f"photos[{photo_id}][is_primary]"
            
            title = form_data.get(title_key)
            description = form_data.get(description_key)
            is_primary_str = form_data.get(is_primary_key, "false").lower()
            is_primary = is_primary_str in ("true", "1", "yes")
            
            # Create SitePhotoInfo
            photo_info = SitePhotoInfo(
                file=file,
                title=title,
                description=description,
                is_primary=is_primary
            )
            
            photos_dict[photo_id] = photo_info
        
        if not photos_dict:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one photo is required"
            )
        
        # Create and validate the form
        form = SitePhotoUploadForm(
            profile_id=profile_id,
            photos=photos_dict
        )
        
        return form
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing site photo upload form: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid form data format"
        )

# Define photo info model
class SitePhotoInfo(BaseModel):
    """Individual photo information"""
    file: UploadFile
    title: Optional[str] = Field(None, description="Photo title")
    description: Optional[str] = Field(None, description="Photo description")
    is_primary: Optional[bool] = Field(False, description="Whether this is the primary photo")

# Main upload form for site photos
class SitePhotoUploadForm(BaseModel):
    """Site photo upload request model"""
    profile_id: str = Field(..., description="Site profile ID")
    photos: Dict[int, SitePhotoInfo] = Field(..., description="Dictionary of photo_id (1-10) to photo info")
    
    @field_validator('photos')
    @classmethod
    def validate_photos(cls, v):
        if not v:
            raise ValueError("At least one photo is required")
        
        # Check photo_id range (1-10)
        for photo_id in v.keys():
            if not (1 <= photo_id <= 10):
                raise ValueError(f"Photo ID must be between 1 and 10, got {photo_id}")
        
        # Check max 10 photos
        if len(v) > 10:
            raise ValueError("Maximum of 10 photos allowed")
        
        # Check only one primary photo
        primary_count = sum(1 for photo in v.values() if photo.is_primary)
        if primary_count > 1:
            raise ValueError("Only one photo can be marked as primary")
        
        return v


async def handler(photo_data: SitePhotoUploadForm, db: DBSession):
    """
    Upload multiple site photos at once
    """
    try:
        profile_id = photo_data.profile_id
        photos_dict = photo_data.photos
        
        # Validate site exists and get kitsa_id
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        result = await db.execute(site_query)
        site = result.scalars().first()
        
        if not site:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Site with profile_id {profile_id} not found"
            )
        
        # Check if frontend is sending a primary photo
        primary_photo_id = None
        for photo_id, photo_info in photos_dict.items():
            if photo_info.is_primary:
                primary_photo_id = photo_id
                break
        
        # If frontend sends a primary photo, unset all existing primaries
        if primary_photo_id is not None:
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
        
        # Get existing photos that match the incoming photo_ids using media_order
        photo_ids_to_replace = list(photos_dict.keys())
        existing_photos_query = select(SiteMedia).where(
            and_(
                SiteMedia.site_id == site.id,
                SiteMedia.media_type == MediaType.PHOTO,
                SiteMedia.media_order.in_(photo_ids_to_replace)
            )
        )
        existing_photos_result = await db.execute(existing_photos_query)
        existing_photos_to_replace = existing_photos_result.scalars().all()
        
        # Always check S3 for existing photos to replace (DB and S3 might be out of sync)
        storage = DataStoreBucketStorage()
        site_profile_prefix = get_s3_paths("site_gallery", kitsa_id=site.kitsa_id).scan_prefix
        all_site_objects = storage.list_objects(site_profile_prefix)
        
        existing_s3_objects_to_delete = []
        
        logger.info(f"Site profile prefix: {site_profile_prefix}")
        logger.info(f"Found {len(all_site_objects)} total S3 objects for site {site.kitsa_id}")
        if all_site_objects:
            logger.info(f"Sample S3 objects: {all_site_objects[:3]}")
        
        # Filter to only objects for photo_ids being replaced
        for obj_key in all_site_objects:
            logger.debug(f"Processing S3 object: {obj_key}")
            
            # Parse the S3 key path to extract photo_id using the site_profile_prefix
            # Expected format: <site_profile_prefix>{photo_id}/{upload_key}/photo_*.webp
            if obj_key.startswith(site_profile_prefix):
                # Get the part after the site_profile_prefix
                suffix = obj_key[len(site_profile_prefix):]
                path_parts = suffix.split('/')
                
                logger.debug(f"Suffix after prefix: {suffix}, path_parts: {path_parts}")
                
                # Expected structure after prefix: {photo_id}/{upload_key}/photo_*.webp
                # So photo_id should be at index 0
                if len(path_parts) >= 2:  # Need at least photo_id and upload_key
                    try:
                        obj_photo_id = int(path_parts[0])  # photo_id is the first part after prefix
                        logger.debug(f"Extracted photo_id: {obj_photo_id} from path_parts[0]: {path_parts[0]}")
                        if obj_photo_id in photo_ids_to_replace:
                            existing_s3_objects_to_delete.append(obj_key)
                            logger.info(f"Will delete S3 object: {obj_key} (photo_id: {obj_photo_id})")
                    except (ValueError, IndexError) as e:
                        # Skip objects that don't match expected format
                        logger.debug(f"Skipping object {obj_key}: {e}")
                        continue
            else:
                logger.debug(f"Object {obj_key} does not start with prefix {site_profile_prefix}")
        
        if existing_s3_objects_to_delete:
            logger.info(f"Found {len(existing_s3_objects_to_delete)} existing S3 objects to delete for photo_ids {photo_ids_to_replace}")
            for obj in existing_s3_objects_to_delete:
                logger.info(f"Marked for deletion: {obj}")
        else:
            logger.warning(f"No S3 objects found to delete for photo_ids {photo_ids_to_replace}")
            logger.warning(f"Site profile prefix was: {site_profile_prefix}")
            logger.warning(f"Total objects found: {len(all_site_objects)}")
        
        # Prepare batch upload requests with MediaUploader
        
        # Create upload requests for each photo
        upload_requests = []
        for photo_id, photo_info in photos_dict.items():
            upload_request = MediaUploadRequest(
                file=photo_info.file,
                media_type="image",
                base_path=get_s3_paths("site_gallery", kitsa_id=site.kitsa_id, photo_slot=photo_id).base_path,
                media_category="gallery"
            )
            upload_requests.append(upload_request)
        
        # Upload all photos using MediaUploader (with automatic rollback on failure)
        uploader = MediaUploader()
        upload_results = await uploader.upload_batch(upload_requests)
        
        # Create SiteMedia records for each uploaded photo
        uploaded_photos = []
        photo_ids_list = list(photos_dict.keys())
        for i, result in enumerate(upload_results):
            # Get photo info from original dict
            photo_id = photo_ids_list[i]
            photo_info = photos_dict[photo_id]
            title = photo_info.title or f"Site photo {photo_id} - {photo_info.file.filename}"
            description = photo_info.description or f"Site photo {photo_id}"
            is_primary = photo_info.is_primary or False
            
            site_media = SiteMedia(
                site_id=site.id,
                media_type=MediaType.PHOTO,
                media_order=photo_id,
                title=title,
                description=description,
                url=result.variant_urls["original"],
                thumbnail_url=result.variant_urls["thumbnail"],
                medium_url=result.variant_urls["medium"],
                source="user_upload",
                is_primary=is_primary,
                file_metadata={}
            )
            
            db.add(site_media)
            
            # Store info for response
            uploaded_photos.append({
                "photo_id": photo_id,
                "title": title,
                "description": description,
                "is_primary": is_primary,
                "urls": {
                    "original": settings.s3_key_to_datastore_url(result.variant_urls["original"]),
                    "thumbnail": settings.s3_key_to_datastore_url(result.variant_urls["thumbnail"]),
                    "medium": settings.s3_key_to_datastore_url(result.variant_urls["medium"])
                }
            })
        
        await db.commit()
        
        logger.info(f"Successfully uploaded {len(uploaded_photos)} photos for site {profile_id}")
        
        # Delete old photo records and S3 objects only after successful database commit
        if existing_photos_to_replace:
            logger.info(f"Deleting {len(existing_photos_to_replace)} old photo records from database for photo_ids {photo_ids_to_replace}")
            for existing_photo in existing_photos_to_replace:
                logger.info(f"Deleting existing photo {existing_photo.id} (media_order {existing_photo.media_order})")
                await db.delete(existing_photo)
            
            # Commit the deletions
            await db.commit()
            logger.info("Successfully deleted old photo records from database")
        
        # Delete old S3 objects after successful database operations
        if existing_s3_objects_to_delete:
            logger.info(f"Deleting {len(existing_s3_objects_to_delete)} old S3 objects after successful upload")
            for obj in existing_s3_objects_to_delete:
                logger.info(f"Deleting S3 object: {obj}")
            storage.delete_objects(existing_s3_objects_to_delete)
            logger.info("S3 deletion completed")
        else:
            logger.info("No S3 objects to delete")
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully uploaded {len(uploaded_photos)} photos",
            data={
                "site_id": site.id,
                "profile_id": profile_id,
                "kitsa_id": site.kitsa_id,
                "uploaded_photos": uploaded_photos,
                "total_uploaded": len(uploaded_photos),
                "primary_photo_id": primary_photo_id
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error uploading site photos: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while uploading photos"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error uploading site photos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred uploading the site photos"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler, MockUploadFile
    
    # Create test form data
    mock_file = MockUploadFile("site_test.jpg", size=(100, 100), color='blue')
    
    # Test photo upload
    mock_file_1 = MockUploadFile("test_1.jpg")
    mock_file_2 = MockUploadFile("test_2.jpg")
    mock_file_3 = MockUploadFile("test_3.jpg")
    
    photo_form = SitePhotoUploadForm(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        photos={
            1: SitePhotoInfo(
                file=mock_file_1,
                is_primary=False
            ),
            2: SitePhotoInfo(
                file=mock_file_2,
                is_primary=False
            ),
            5: SitePhotoInfo(
                file=mock_file_3,
                is_primary=False
            )
        }
    )
    
    print("🧪 Testing Site Photo Upload Handler")
    print("=" * 50)
    result = test_handler(handler, photo_form, stage='dev')
    print(result)