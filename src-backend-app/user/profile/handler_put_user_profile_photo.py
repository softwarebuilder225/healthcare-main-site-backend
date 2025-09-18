import logging
import uuid
import io
from datetime import datetime
from typing import Optional, List
from fastapi import HTTPException, status, UploadFile
from pydantic import BaseModel, Field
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

# Define request model
class UserProfilePhotoForm(BaseModel):
    """User profile photo upload request model"""
    user_id: Optional[int] = Field(None, description="User ID - Added by system from authentication context")
    file: UploadFile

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
        
        # Clear ALL existing profile photos for this user before uploading new ones
        existing_objects = list_user_profile_objects(user_id)
        if existing_objects:
            logger.info(f"Clearing {len(existing_objects)} existing profile photos for user {user_id}")
            delete_s3_objects(existing_objects)
        
        # Generate unique filename base
        random_key = str(uuid.uuid4())
        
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
            cloudfront_path = f"user_profile/{user_id}/{random_key}/profile_{variant_name}.webp"
            s3_key = settings.get_authenticated_s3_key(cloudfront_path)
            
            # Upload to S3
            if not upload_to_s3(processed_data, s3_key):
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to upload {variant_name} image"
                )
            
            # Store S3 key (without the authenticated/ prefix for storage)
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