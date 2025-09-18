import logging
from typing import List
from fastapi import HTTPException, status
import boto3
from botocore.exceptions import ClientError
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

# Initialize S3 client
s3_client = boto3.client('s3')

def list_user_profile_objects(user_id: int) -> List[str]:
    """List all existing profile photo objects for a user"""
    try:
        bucket = settings.DATASTORE_BUCKET
        prefix = settings.get_authenticated_s3_key(f"user_profile/{user_id}/")
        
        logger.info(f"Listing objects in bucket={bucket}, prefix={prefix}")
        
        response = s3_client.list_objects_v2(
            Bucket=bucket,
            Prefix=prefix
        )
        
        objects = []
        if 'Contents' in response:
            objects = [obj['Key'] for obj in response['Contents']]
            logger.info(f"Found {len(objects)} existing objects: {objects}")
        else:
            logger.info("No existing objects found")
        
        return objects
        
    except ClientError as e:
        logger.error(f"Error listing S3 objects: {str(e)}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error listing S3 objects: {str(e)}")
        return []

def delete_s3_objects(object_keys: List[str]) -> None:
    """Delete multiple S3 objects"""
    if not object_keys:
        logger.info("No objects to delete")
        return
    
    try:
        bucket = settings.DATASTORE_BUCKET
        logger.info(f"Deleting {len(object_keys)} objects from bucket={bucket}")
        
        # Prepare delete request (batch delete for efficiency)
        delete_objects = {'Objects': [{'Key': key} for key in object_keys]}
        
        response = s3_client.delete_objects(
            Bucket=bucket,
            Delete=delete_objects
        )
        
        # Log results
        if 'Deleted' in response:
            deleted_count = len(response['Deleted'])
            logger.info(f"Successfully deleted {deleted_count} objects")
            for deleted in response['Deleted']:
                logger.info(f"Deleted: {deleted['Key']}")
        
        if 'Errors' in response:
            error_count = len(response['Errors'])
            logger.error(f"Failed to delete {error_count} objects")
            for error in response['Errors']:
                logger.error(f"Delete error - Key: {error['Key']}, Code: {error['Code']}, Message: {error['Message']}")
                
    except ClientError as e:
        logger.error(f"Error deleting S3 objects: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error deleting S3 objects: {str(e)}")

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
        
        # Check if user currently has any photos in database (now storing S3 keys)
        has_photos = any([
            user.profile_photo_original_url,
            user.profile_photo_thumbnail_url,
            user.profile_photo_medium_url
        ])
        
        # List all existing profile photo objects in S3
        existing_objects = list_user_profile_objects(user_id)
        
        # Check if there's anything to delete
        if not has_photos and not existing_objects:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No profile photos to delete",
                data={"user_id": user_id, "deleted_objects_count": 0}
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
        
        # Delete all profile photo objects from S3
        if existing_objects:
            logger.info(f"Deleting {len(existing_objects)} profile photo objects from S3")
            delete_s3_objects(existing_objects)
        else:
            logger.info("No S3 objects found to delete")
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile photos deleted successfully",
            data={
                "user_id": user_id,
                "deleted_objects_count": len(existing_objects)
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