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
from common.media.uploader import MediaUploader, MediaUploadRequest
from common.media.s3_paths import get_s3_paths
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
                # Use MediaUploader for single photo upload with variants
                uploader = MediaUploader()
                base_path = get_s3_paths("org_profile_photo", org_id=org.id).base_path
                
                upload_request = MediaUploadRequest(
                    file=form.profile_photo,
                    media_type="image",
                    base_path=base_path,
                    media_category="profile"
                )
                
                result = await uploader.upload_single(upload_request)
                
                # Map variant URLs to database fields
                update_data.update({
                    'profile_photo_original_url': result.variant_urls.get('original'),
                    'profile_photo_thumbnail_url': result.variant_urls.get('thumbnail'),
                    'profile_photo_medium_url': result.variant_urls.get('medium'),
                })
                
                # Track new S3 keys to exclude from cleanup
                new_photo_s3_keys = [result.results[key].s3_key for key in result.results.keys()]
                
                logger.info(f"Uploaded org profile photo for {org.id}: {result.variant_urls}")
                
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
        
        # Clean up ALL old photos from S3 after successful commit
        # This is more robust than tracking individual URLs - it handles DB/S3 sync issues
        if form.profile_photo is not None:
            try:
                uploader.cleanup_old_media(
                    scan_prefix=get_s3_paths("org_profile_photo", org_id=org.id).scan_prefix,
                    exclude_keys=new_photo_s3_keys
                )
                logger.info(f"Cleaned up old profile photos for org {org.id}")
            except Exception as cleanup_error:
                # Log but don't fail the request if cleanup fails
                logger.warning(f"Failed to clean up old photos from S3: {str(cleanup_error)}")
        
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
    from common.utils.utils_test import test_handler, MockUploadFile
    
    # Create test form data
    mock_file = MockUploadFile("org_test.jpg", size=(100, 100), color='green')
    photo_form = OrgProfileUploadForm(
        user_id=1,
        profile_id="demo-org-san-francisco-2eab06",
        active_org_id=1,
        profile_photo=mock_file
    )
    print("🧪 Testing Organization Profile Photo Upload Handler")
    print("=" * 50)
    result = test_handler(handler, photo_form, stage='dev')
    print(result)