import logging
from typing import Optional, List
from fastapi import HTTPException, status, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import UserProfile, User
from common.utils.config_settings import get_settings
from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3,
    delete_s3_objects, list_profile_objects, generate_random_key,
    get_user_profile_prefix
)

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

# Define request model
class UserProfilePhotoForm(BaseModel):
    """User profile photo upload request model"""
    user_id: Optional[int] = Field(None, description="User ID - Added by system from authentication context")
    file: UploadFile

async def handler(photo_data: UserProfilePhotoForm, db: DBSession):
    """
    Upload and process user profile photo
    """
    try:
        user_id = photo_data.user_id
        file = photo_data.file
        
        # Validate user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Validate file
        validate_image_file(file)
        
        # Read file data
        file_data = await file.read()
        
        # Identify existing profile photos to delete (but don't delete them yet)
        user_prefix = get_user_profile_prefix(user_id)
        existing_objects = list_profile_objects(user_prefix)
        if existing_objects:
            logger.info(f"Found {len(existing_objects)} existing profile photos for user {user_id} to delete after successful upload")
        
        # Generate unique filename base
        random_key = generate_random_key()
        
        # Process and upload images using loop to avoid repetition
        uploaded_keys = {}
        
        # Define image variants to process
        image_variants = [
            ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 90),
            ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 80),
            ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 80)
        ]
        
        for variant_name, size, quality in image_variants:
            # Process image
            processed_data = process_image(file_data, size, quality=quality)
            
            # Generate S3 key and CloudFront path
            # Store with authenticated/ prefix for user profiles (they are private)
            cloudfront_path = f"authenticated/user_profile/{user_id}/{random_key}/profile_{variant_name}.webp"
            s3_key = settings.get_authenticated_s3_key(f"user_profile/{user_id}/{random_key}/profile_{variant_name}.webp")
            
            # Upload to S3
            if not upload_photo_to_s3(processed_data, s3_key):
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to upload {variant_name} image"
                )
            
            # Store S3 key (with the authenticated/ prefix for proper URL generation)
            uploaded_keys[variant_name] = cloudfront_path
            logger.info(f"Uploaded {variant_name} image with key: {cloudfront_path}")
        
        logger.info(f"Successfully uploaded all profile images for user {user_id}")
        
        # Update User table with S3 keys (stored in existing URL columns)
        photo_data = {
            "profile_photo_original_url": uploaded_keys["original"],
            "profile_photo_thumbnail_url": uploaded_keys["thumbnail"],
            "profile_photo_medium_url": uploaded_keys["medium"],
        }
        
        logger.info(f"Updating user {user_id} with new photo keys: {photo_data}")
        
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(**photo_data)
        )
        
        await db.commit()
        logger.info(f"Successfully updated database for user {user_id}")
        
        # Only delete old photos after successful database commit
        if existing_objects:
            logger.info(f"Deleting {len(existing_objects)} old profile photos after successful upload")
            delete_s3_objects(existing_objects)
        
        # Return success response with dynamically generated URLs
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile photo uploaded successfully",
            data={
                "user_id": user_id,
                "profile_photo_original_url": settings.s3_key_to_datastore_url(uploaded_keys["original"]),
                "profile_photo_thumbnail_url": settings.s3_key_to_datastore_url(uploaded_keys["thumbnail"]),
                "profile_photo_medium_url": settings.s3_key_to_datastore_url(uploaded_keys["medium"]),
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error uploading photo: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while uploading photo"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error uploading photo: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred uploading your photo"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Create a simple mock file that inherits from UploadFile
    from fastapi import UploadFile as FastAPIUploadFile
    from io import BytesIO
    from PIL import Image
    
    class MockUploadFile(FastAPIUploadFile):
        def __init__(self, filename: str = "test.jpg"):
            # Create a valid test image programmatically
            test_image = Image.new('RGB', (100, 100), color='red')
            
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
    mock_file = MockUploadFile("test.jpg")
    
    photo_form = UserProfilePhotoForm(
        user_id=1,  # Test user ID
        file=mock_file
    )
    
    print("🧪 Testing User Profile Photo Upload Handler")
    print("=" * 50)
    result = test_handler(handler, photo_form, stage='dev')
    print(result)