import logging
from typing import List
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.utils.config_settings import get_settings
from common.utils.utils_photos import delete_s3_objects, list_profile_objects, get_user_profile_prefix

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

async def handler(user_id: int, db: DBSession):
    """
    Delete user profile photo and clean up S3 files
    """
    try:
        # Validate user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User with ID {user_id} not found",
                data={"user_id": user_id, "error": "USER_NOT_FOUND"}
            )
        
        # Check if user currently has any photos in database (S3 keys stored in URL columns)
        has_photos = any([
            user.profile_photo_original_url,
            user.profile_photo_thumbnail_url,
            user.profile_photo_medium_url
        ])
        
        # List all existing profile photo objects in S3 (independent check)
        user_prefix = get_user_profile_prefix(user_id)
        existing_objects = list_profile_objects(user_prefix)
        
        # Check if there's anything to delete
        if not has_photos and not existing_objects:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No profile photos to delete",
                data={
                    "user_id": user_id, 
                    "database_had_photos": False,
                    "s3_objects_found": 0
                }
            )
        
        # Update database first to clear photo keys (stored in URL columns)
        photo_data = {
            "profile_photo_original_url": None,
            "profile_photo_thumbnail_url": None,
            "profile_photo_medium_url": None,
        }
        
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(**photo_data)
        )
        
        await db.commit()
        logger.info(f"Successfully cleared photo keys from database for user {user_id}")
        
        # Independent S3 cleanup
        s3_deletion_success = True
        s3_error_details = None
        
        if existing_objects:
            try:
                logger.info(f"Deleting {len(existing_objects)} profile photo objects from S3")
                delete_s3_objects(existing_objects)
                logger.info(f"Successfully deleted {len(existing_objects)} S3 objects")
            except Exception as s3_error:
                s3_deletion_success = False
                s3_error_details = str(s3_error)
                logger.error(f"Failed to delete S3 objects: {s3_error}")
        else:
            logger.info("No S3 objects found to delete")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile photos deleted successfully",
            data={
                "user_id": user_id,
                "database_cleared": True,
                "database_had_photos": has_photos,
                "s3_objects_found": len(existing_objects),
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting photos: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting photos",
            data={"user_id": user_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting photos: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred deleting your photos",
            data={"user_id": user_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    user_id = 1
    result = test_handler(handler, user_id, stage='dev')
    print(result)