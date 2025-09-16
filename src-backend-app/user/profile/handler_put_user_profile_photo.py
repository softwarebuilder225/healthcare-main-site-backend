import logging
import uuid
import io
from datetime import datetime
from typing import Optional, List
from fastapi import HTTPException, status, UploadFile
from PIL import Image, ImageOps
import boto3
from botocore.exceptions import ClientError
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import UserProfile, User
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

# Initialize S3 client
s3_client = boto3.client('s3')

def validate_image_file(file: UploadFile) -> None:
    """Validate uploaded image file"""
    # Check file extension
    if not any(file.filename.lower().endswith(ext) for ext in settings.PROFILE_ALLOWED_EXTENSIONS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed: {', '.join(settings.PROFILE_ALLOWED_EXTENSIONS)}"
        )
    
    # Reset file position to beginning
    file.file.seek(0, 2)  # Seek to end
    file_size = file.file.tell()
    file.file.seek(0)  # Reset to beginning
    
    if file_size > settings.PROFILE_MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size: {settings.PROFILE_MAX_FILE_SIZE // (1024*1024)}MB"
        )

def process_image(image_data: bytes, size: tuple, quality: int = 85) -> bytes:
    """Process image: resize, optimize, convert to WebP"""
    try:
        # Open image
        image = Image.open(io.BytesIO(image_data))
        
        # Handle EXIF orientation
        image = ImageOps.exif_transpose(image)
        
        # Convert to RGB if necessary (for WebP conversion)
        if image.mode in ("RGBA", "P"):
            image = image.convert("RGB")
        
        # Resize image maintaining aspect ratio
        image.thumbnail(size, Image.Resampling.LANCZOS)
        
        # Create a square canvas and center the image
        canvas = Image.new("RGB", size, (255, 255, 255))  # White background
        
        # Calculate position to center the image
        x = (size[0] - image.size[0]) // 2
        y = (size[1] - image.size[1]) // 2
        canvas.paste(image, (x, y))
        
        # Save as WebP
        output_buffer = io.BytesIO()
        canvas.save(output_buffer, format="WebP", quality=quality, optimize=True)
        
        return output_buffer.getvalue()
        
    except Exception as e:
        logger.error(f"Error processing image: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file or processing error"
        )

def upload_to_s3(file_data: bytes, key: str, content_type: str = "image/webp") -> bool:
    """Upload file to S3"""
    try:
        s3_client.put_object(
            Bucket=settings.DATASTORE_BUCKET,
            Key=key,
            Body=file_data,
            ContentType=content_type,
            Metadata={
                "uploaded_at": datetime.utcnow().isoformat()
            }
        )
        return True
    except ClientError as e:
        logger.error(f"Error uploading to S3: {str(e)}")
        return False

def list_user_profile_objects(user_id: int) -> List[str]:
    """List all existing profile photo objects for a user"""
    try:
        bucket = settings.DATASTORE_BUCKET
        prefix = f"authenticated/user_profile/{user_id}/"
        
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

async def handler(user_id: int, file: UploadFile, db: DBSession):
    """
    Upload and process user profile photo
    """
    try:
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
        
        # List existing profile photos for cleanup later
        existing_objects = list_user_profile_objects(user_id)
        
        # Generate unique filename base
        random_key = str(uuid.uuid4())
        base_key = f"authenticated/user_profile/{user_id}/{random_key}"
        
        # Process and upload images
        uploaded_urls = {}
        
        # Process original (high-res but limited)
        original_data = process_image(file_data, settings.PROFILE_ORIGINAL_MAX_SIZE, quality=90)
        original_key = f"{base_key}/profile_original.webp"
        
        if upload_to_s3(original_data, original_key):
            uploaded_urls["original"] = f"{settings.DATASTORE_CLOUDFRONT}/{original_key}"
            logger.info(f"Uploaded original image: {uploaded_urls['original']}")
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload original image"
            )
        
        # Process thumbnail (use small size for thumbnail)
        thumbnail_data = process_image(file_data, settings.PROFILE_THUMBNAIL_SIZES["small"], quality=80)
        thumbnail_key = f"{base_key}/profile_thumbnail.webp"
        
        if upload_to_s3(thumbnail_data, thumbnail_key):
            uploaded_urls["thumbnail"] = f"{settings.DATASTORE_CLOUDFRONT}/{thumbnail_key}"
            logger.info(f"Uploaded thumbnail image: {uploaded_urls['thumbnail']}")
        else:
            # Clean up uploaded original
            delete_s3_objects([original_key])
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload thumbnail image"
            )
        
        # Process medium size
        medium_data = process_image(file_data, settings.PROFILE_THUMBNAIL_SIZES["medium"], quality=80)
        medium_key = f"{base_key}/profile_medium.webp"
        
        if upload_to_s3(medium_data, medium_key):
            uploaded_urls["medium"] = f"{settings.DATASTORE_CLOUDFRONT}/{medium_key}"
            logger.info(f"Uploaded medium image: {uploaded_urls['medium']}")
        else:
            # Clean up uploaded files
            delete_s3_objects([original_key, thumbnail_key])
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload medium image"
            )
        
        # Update User table with photo URLs
        photo_data = {
            "profile_photo_original_url": uploaded_urls["original"],
            "profile_photo_thumbnail_url": uploaded_urls["thumbnail"],
            "profile_photo_medium_url": uploaded_urls["medium"],
        }
        
        logger.info(f"Updating user {user_id} with new photo URLs: {photo_data}")
        
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(**photo_data)
        )
        
        await db.commit()
        logger.info(f"Successfully updated database for user {user_id}")
        
        # Clean up old photos after successful database update
        if existing_objects:
            logger.info(f"Cleaning up {len(existing_objects)} old profile photos")
            delete_s3_objects(existing_objects)
        else:
            logger.info("No old profile photos to clean up")
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile photo uploaded successfully",
            data={
                "user_id": user_id,
                "profile_photo_original_url": uploaded_urls["original"],
                "profile_photo_thumbnail_url": uploaded_urls["thumbnail"],
                "profile_photo_medium_url": uploaded_urls["medium"],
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
    import asyncio
    import sys
    from io import BytesIO
    from common.utils.utils_test import test_handler
    
    # Mock UploadFile class for testing
    class MockUploadFile:
        def __init__(self, file_path: str):
            with open(file_path, 'rb') as f:
                self.file_content = f.read()
            self.filename = file_path.split('/')[-1]
            self.file = BytesIO(self.file_content)
            self.content_type = "image/jpeg"
        
        async def read(self):
            return self.file_content
    
    # Test function
    async def test_upload():
        from common.utils.utils_test import get_test_db
        
        # You need to provide a path to an image file on your Mac
        image_path = input("Enter the path to an image file (e.g., /Users/yourusername/Desktop/photo.jpg): ")
        
        try:
            # Create mock UploadFile
            mock_file = MockUploadFile(image_path)
            
            # Test user ID (you can change this to test with different users)
            test_user_id = int(input("Enter user ID to test (e.g., 1): ") or "1")
            
            print(f"Testing upload for user_id: {test_user_id}")
            print(f"File: {mock_file.filename}")
            print(f"File size: {len(mock_file.file_content)} bytes")
            
            # Get test database session
            async with get_test_db() as db:
                result = await handler(test_user_id, mock_file, db)
                print("\n✅ Upload successful!")
                print(f"Result: {result}")
                
        except FileNotFoundError:
            print(f"❌ File not found: {image_path}")
        except Exception as e:
            print(f"❌ Error: {str(e)}")
    
    # Run test
    print("🧪 Testing User Profile Photo Upload Handler")
    print("=" * 50)
    asyncio.run(test_upload())