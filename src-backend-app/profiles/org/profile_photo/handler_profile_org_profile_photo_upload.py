import logging
from typing import Dict
from fastapi import HTTPException, status, UploadFile, Request, Depends
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization
from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3, 
    generate_random_key
)
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin
# Set up logging
logger = logging.getLogger(__name__)

class OrgProfileUploadForm(BaseModel):
    """Individual photo information"""
    profile_id      : str = Field(..., description="Organization Profile ID")
    user_id         : int = Field(..., description="User ID performing the upload")
    active_org_id   : int = Field(..., description="Active organization ID")
    profile_photo: UploadFile = Field(..., description="Organization profile photo")


# Custom dependency to parse multipart form data for org profile photo upload
async def parse_org_profile_photo_upload_form(request: Request) -> OrgProfileUploadForm:
    """
    Custom dependency to parse multipart form data for organization profile photo upload.
    Handles the binary file upload without trying to decode it as UTF-8.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract profile_photo file
        profile_photo = form_data.get("profile_photo")
        
        if not profile_photo:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="profile_photo is required"
            )
        
        # Check if it's actually a file (UploadFile)
        if not hasattr(profile_photo, 'filename') or not hasattr(profile_photo, 'read'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="profile_photo must be a valid file upload"
            )
        
        # Create form with placeholder values (will be set in route handler)
        # The profile_id, user_id, and active_org_id are set in the route handler from user context
        form = OrgProfileUploadForm(
            profile_id="",  # Will be set in route handler
            user_id=0,  # Will be set in route handler
            active_org_id=0,  # Will be set in route handler
            profile_photo=profile_photo
        )
        
        return form
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing org profile photo upload form: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid form data format"
        )


async def handler(form: OrgProfileUploadForm, db: DBSession):
    try:
        profile_id = form.profile_id
        user_id = form.user_id
        active_org_id = form.active_org_id
        
        # Check if organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.FAILURE,
                message=f"Profile with ID {profile_id} not found"
            )
        
        # Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        has_permission = True
        if not is_kitsa_admin:
            if active_org_id != org.id:
                return StandardResponse(
                    status=ResponseStatus.FAILURE,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}"
                )
            
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
        if not has_permission:
            return StandardResponse(
                status=ResponseStatus.FAILURE,
                message="User does not have permission to update organization profile photo."
            )
        update_data = {}
        if form.profile_photo is not None:
            try:
                validate_image_file(form.profile_photo)
                file_data = await form.profile_photo.read()

                random_key = generate_random_key()
                settings = get_settings()

                image_variants = [
                    ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 90),
                    ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 80),
                    ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 80)
                ]

                photo_urls: Dict[str, str] = {}
                for variant_name, size, quality in image_variants:
                    processed_data = process_image(file_data, size, quality=quality)
                    # Use public org profile path, consistent with utility functions
                    cloudfront_path = f"public/org_profile/{org.id}/{random_key}/profile_{variant_name}.webp"
                    s3_key = settings.get_public_s3_key(f"org_profile/{org.id}/{random_key}/profile_{variant_name}.webp")

                    if not upload_photo_to_s3(processed_data, s3_key):
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Failed to upload {variant_name} image"
                        )

                    photo_urls[variant_name] = cloudfront_path
                    logger.info(f"Uploaded org profile photo {variant_name} for {org.id}: {cloudfront_path}")

                # Merge photo URL updates into update_data
                update_data.update({
                    'profile_photo_original_url': photo_urls.get('original'),
                    'profile_photo_thumbnail_url': photo_urls.get('thumbnail'),
                    'profile_photo_medium_url': photo_urls.get('medium'),
                })
            except Exception as photo_error:
                logger.error(f"Error processing org profile photo: {str(photo_error)}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Error processing profile photo: {str(photo_error)}"
                )
        # Update organization main fields
        update_stmt = update(Organization).where(Organization.id == org.id).values(**update_data)
        await db.execute(update_stmt)
        await db.commit()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization profile photo updated successfully.",
            data={"organization_id": org.id}
        )
    except SQLAlchemyError as db_error:
        logger.error(f"Database error updating organization profile photo: {str(db_error)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating organization profile photo."
        )
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred."
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    from fastapi import UploadFile as FastAPIUploadFile
    from io import BytesIO
    from PIL import Image
    
    class MockUploadFile(FastAPIUploadFile):
        def __init__(self, filename: str = "test.jpg"):
            # Create a valid test image programmatically
            test_image = Image.new('RGB', (100, 100), color='green')
            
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
    photo_form = OrgProfileUploadForm(
        user_id=43,
        profile_id="example-org",
        active_org_id=7,
        profile_photo=mock_file
    )
    print("🧪 Testing Organization Profile Photo Upload Handler")
    print("=" * 50)
    result = test_handler(handler, photo_form, stage='dev')
    print(result)