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
from common.media.uploader import MediaUploader, MediaUploadRequest
from common.media.storage import DataStoreBucketStorage
from common.media.s3_paths import get_s3_paths
from common.cache.route_cache import invalidate_cache_for_entities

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
        
        # Upload using unified media uploader
        uploader = MediaUploader()
        request = MediaUploadRequest(
            file=file,
            media_type="image",
            base_path=get_s3_paths("user_profile_photo", user_id=user_id).base_path,
            media_category="profile",
            metadata={"user_id": str(user_id)}
        )
        
        results = await uploader.upload_single(request)
        
        uploaded_keys = {
            "original": results.variant_urls["original"],
            "thumbnail": results.variant_urls["thumbnail"],
            "medium": results.variant_urls["medium"]
        }
        
        # Track new S3 keys to exclude from cleanup
        new_photo_s3_keys = [results.results[key].s3_key for key in results.results.keys()]
        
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

        # Invalidate both public and own profile caches so photo URLs stay in sync.
        try:
            await invalidate_cache_for_entities(
                keys=["profile/user/info"],
                invalidation_params={"profile_id": user.profile_id},
            )
            await invalidate_cache_for_entities(
                keys=["profile/user/own_info"],
                invalidation_params={"user_id": user.id},
            )
        except Exception as cache_err:
            logger.warning(f"Cache invalidation error after photo upload: {cache_err}")

        # Clean up ALL old photos from S3 after successful commit
        # This is more robust than tracking individual URLs - it handles DB/S3 sync issues
        try:
            uploader.cleanup_old_media(
                scan_prefix=get_s3_paths("user_profile_photo", user_id=user_id).scan_prefix,
                exclude_keys=new_photo_s3_keys
            )
            logger.info(f"Cleaned up old profile photos for user {user_id}")
        except Exception as cleanup_error:
            # Log but don't fail the request if cleanup fails
            logger.warning(f"Failed to clean up old photos from S3: {str(cleanup_error)}")
        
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
    from common.utils.utils_test import test_handler, MockUploadFile
    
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