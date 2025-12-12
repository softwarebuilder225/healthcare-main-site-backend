import logging
from typing import List, Optional, Dict
from fastapi import HTTPException, status, UploadFile, Form, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.future import select
from sqlalchemy import and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3, 
    delete_s3_objects, list_profile_objects, generate_random_key,
    get_org_photos_prefix
)
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

class OrgPhotoInfo(BaseModel):
    """Individual photo information"""
    file: UploadFile
    title: Optional[str] = Field(None, description="Photo title")
    description: Optional[str] = Field(None, description="Photo description")
    is_primary: Optional[bool] = Field(False, description="Whether this is the primary photo")

# Main upload form for organization photos
class OrgPhotoUploadForm(BaseModel):
    """Organization photo upload request model"""
    profile_id      : str = Field(..., description="Organization Profile ID")
    user_id         : int = Field(..., description="User ID")
    active_org_id   : int = Field(..., description="Active organization ID")
    photos: Dict[int, OrgPhotoInfo] = Field(..., description="Dictionary of photo_id (1-10) to photo info")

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

# Custom dependency to parse multipart form data for Org photo uploads
async def parse_org_photo_upload_form(request: Request) -> 'OrgPhotoUploadForm':
    """
    Custom dependency to parse multipart form data for Org photo uploads.
    Handles the complex nested structure: photos[1][file], photos[1][title], etc.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract required fields
        profile_id = form_data.get("profile_id")
        user_id = form_data.get("user_id")
        active_org_id = form_data.get("active_org_id")
        
        if not profile_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="profile_id is required"
            )
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="user_id is required"
            )
        if not active_org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="active_org_id is required"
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
            
            # Create OrgPhotoInfo
            photo_info = OrgPhotoInfo(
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
        form = OrgPhotoUploadForm(
            profile_id=profile_id,
            user_id=int(user_id),
            active_org_id=int(active_org_id),
            photos=photos_dict
        )
        
        return form
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing Org photo upload form: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid form data format"
        )


async def handler(photo_data: OrgPhotoUploadForm, db: DBSession):
    """
    Upload multiple organization photos at once
    """
    try:
        profile_id = photo_data.profile_id
        user_id = photo_data.user_id
        active_org_id = photo_data.active_org_id
        photos_dict = photo_data.photos
        
        # Validate organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        result = await db.execute(org_query)
        organization = result.scalars().first()
        
        if not organization:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile with id {profile_id} not found"
            )
        
        # Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin:
            if active_org_id != organization.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Organization does not have access to Organization profile with ID {profile_id}"
                )
            
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            if not has_permission:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to upload organization photos. Organization admin or superadmin role required."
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
                update(OrganizationMedia)
                .where(
                    and_(
                        OrganizationMedia.org_id == organization.id,
                        OrganizationMedia.media_type == MediaType.PHOTO,
                        OrganizationMedia.is_primary == True
                    )
                )
                .values(is_primary=False)
            )
        
        # Get existing photos that match the incoming photo_ids using media_order
        photo_ids_to_replace = list(photos_dict.keys())
        existing_photos_query = select(OrganizationMedia).where(
            and_(
                OrganizationMedia.org_id == organization.id,
                OrganizationMedia.media_type == MediaType.PHOTO,
                OrganizationMedia.media_order.in_(photo_ids_to_replace)
            )
        )
        existing_photos_result = await db.execute(existing_photos_query)
        existing_photos_to_replace = existing_photos_result.scalars().all()
        
        # Always check S3 for existing photos to replace (DB and S3 might be out of sync)
        existing_s3_objects_to_delete = []

        # Get all S3 objects for this organization's photos using config settings
        org_photos_prefix = get_org_photos_prefix(organization.id)
        all_org_objects = list_profile_objects(org_photos_prefix)

        logger.info(f"Organization photos prefix: {org_photos_prefix}")
        logger.info(f"Found {len(all_org_objects)} total S3 objects for organization {organization.org_uq_id}")
        if all_org_objects:
            logger.info(f"Sample S3 objects: {all_org_objects[:3]}")
        
        # Filter to only objects for photo_ids being replaced
        for obj_key in all_org_objects:
            logger.debug(f"Processing S3 object: {obj_key}")

            # Parse the S3 key path to extract photo_id using the org_photos_prefix
            # Expected format: <org_photos_prefix>{photo_id}/{upload_key}/photo_*.webp
            if obj_key.startswith(org_photos_prefix):
                # Get the part after the org_photos_prefix
                suffix = obj_key[len(org_photos_prefix):]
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
                logger.debug(f"Object {obj_key} does not start with prefix {org_photos_prefix}")
        
        if existing_s3_objects_to_delete:
            logger.info(f"Found {len(existing_s3_objects_to_delete)} existing S3 objects to delete for photo_ids {photo_ids_to_replace}")
            for obj in existing_s3_objects_to_delete:
                logger.info(f"Marked for deletion: {obj}")
        else:
            logger.warning(f"No S3 objects found to delete for photo_ids {photo_ids_to_replace}")
            logger.warning(f"Organization photos prefix was: {org_photos_prefix}")
            logger.warning(f"Total objects found: {len(all_org_objects)}")

        # Process each photo
        uploaded_photos = []
        
        for photo_id, photo_info in photos_dict.items():
            file = photo_info.file
            title = photo_info.title or f"Organization photo {photo_id} - {file.filename}"
            description = photo_info.description or f"Organization photo {photo_id}"
            is_primary = photo_info.is_primary or False
            
            # Validate file
            validate_image_file(file)
            
            # Read file data
            file_data = await file.read()
            
            # Generate unique filename base (temp variable, not stored in metadata)
            upload_key = generate_random_key()
            
            # Process and upload images
            uploaded_urls = {}
            
            # Define image variants to process
            image_variants = [
                ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 100),
                ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 100),
                ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 100)
            ]
            
            for variant_name, size, quality in image_variants:
                # Process image
                processed_data = process_image(file_data, size, quality=quality)
                
                # Generate CloudFront path with photo_id  
                # Store with public/ prefix for org photos (they are public)
                cloudfront_path = f"public/org_photos/{organization.id}/{photo_id}/{upload_key}/photo_{variant_name}.webp"
                
                # Generate S3 key for upload (already has public/ prefix)
                s3_key = settings.get_public_s3_key(f"org_photos/{organization.id}/{photo_id}/{upload_key}/photo_{variant_name}.webp")

                logger.debug(f"CloudFront path: {cloudfront_path}")
                logger.debug(f"S3 key for upload: {s3_key}")
                
                # Upload to S3
                if not upload_photo_to_s3(processed_data, s3_key):
                    # Clean up any previously uploaded files for this batch (NOT existing photos)
                    for prev_photo in uploaded_photos:
                        prev_photo_id = prev_photo["photo_id"]
                        prev_upload_key = prev_photo["upload_key"]
                        # Use config settings for cleanup prefix
                        cleanup_org_prefix = get_org_photos_prefix(organization.id)
                        prev_prefix = f"{cleanup_org_prefix}{prev_photo_id}/{prev_upload_key}/"
                        prev_objects = list_profile_objects(prev_prefix)
                        if prev_objects:
                            logger.info(f"Cleaning up {len(prev_objects)} newly uploaded objects for failed batch")
                            delete_s3_objects(prev_objects)
                    
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Failed to upload {variant_name} image for photo {photo_id}"
                    )
                
                # Store CloudFront path (not full URL)
                uploaded_urls[variant_name] = cloudfront_path
                logger.info(f"Uploaded {variant_name} image for photo {photo_id} with key: {cloudfront_path}")

            # Create OrganizationMedia record with media_order and empty file_metadata
            org_media = OrganizationMedia(
                org_id=organization.id,
                media_type=MediaType.PHOTO,
                media_order=photo_id,  # Use photo_id as media_order
                title=title,
                description=description,
                url=uploaded_urls["original"],
                thumbnail_url=uploaded_urls["thumbnail"],
                medium_url=uploaded_urls["medium"],
                source="user_upload",
                is_primary=is_primary,
                file_metadata={}  # Keep empty as requested
            )

            db.add(org_media)

            # Store info for response (include upload_key for cleanup purposes)
            uploaded_photos.append({
                "photo_id": photo_id,
                "title": title,
                "description": description,
                "is_primary": is_primary,
                "urls": {
                    "original": settings.s3_key_to_datastore_url(uploaded_urls["original"]),
                    "thumbnail": settings.s3_key_to_datastore_url(uploaded_urls["thumbnail"]),
                    "medium": settings.s3_key_to_datastore_url(uploaded_urls["medium"])
                },
                "upload_key": upload_key  # Store in temp response for cleanup
            })
        
        await db.commit()

        logger.info(f"Successfully uploaded {len(uploaded_photos)} photos for organization {organization.org_uq_id}")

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
            delete_s3_objects(existing_s3_objects_to_delete)
            logger.info("S3 deletion completed")
        else:
            logger.info("No S3 objects to delete")
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully uploaded {len(uploaded_photos)} photos",
            data={
                "organization_id": organization.id,
                "org_uq_id": organization.org_uq_id,
                "uploaded_photos": uploaded_photos,
                "total_uploaded": len(uploaded_photos),
                "primary_photo_id": primary_photo_id
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error uploading organization photos: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while uploading photos"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error uploading organization photos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred uploading the organization photos"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from fastapi import UploadFile as FastAPIUploadFile
    from io import BytesIO
    from PIL import Image
    
    class MockUploadFile(FastAPIUploadFile):
        def __init__(self, filename: str = "test.jpg"):
            # Create a valid test image programmatically
            test_image = Image.new('RGB', (100, 100), color='blue')
            
            # Save to BytesIO as JPEG
            image_buffer = BytesIO()
            test_image.save(image_buffer, format='JPEG', quality=90)
            image_bytes = image_buffer.getvalue()
            
            # Reset buffer position
            image_buffer.seek(0)
            
            # Initialize with proper parameters
            super().__init__(
                file=image_buffer,
                filename=filename,
                headers={"content-type": "image/jpeg"}
            )
            self._content = image_bytes
        
        async def read(self) -> bytes:
            return self._content
    
    # Create test form data
    mock_file = MockUploadFile("org_test.jpg")
    
    # Test photo upload
    mock_file_1 = MockUploadFile("test_1.jpg")
    mock_file_2 = MockUploadFile("test_2.jpg")
    mock_file_3 = MockUploadFile("test_3.jpg")
    
    photo_form = OrgPhotoUploadForm(
        profile_id="example-org",
        user_id=43,
        active_org_id=7,
        photos={
            1: OrgPhotoInfo(
                file=mock_file_1,
                is_primary=False
            ),
            2: OrgPhotoInfo(
                file=mock_file_2,
                is_primary=False
            ),
            5: OrgPhotoInfo(
                file=mock_file_3,
                is_primary=False
            )
        }
    )
    
    print("🧪 Testing Organization Photo Upload Handler")
    print("=" * 50)
    result = test_handler(handler, photo_form, stage='dev')
    print(result)