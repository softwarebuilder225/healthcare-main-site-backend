import logging
from typing import List
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError


from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization
from common.utils.config_settings import get_settings
from common.media.uploader import MediaUploader
from common.media.s3_paths import get_s3_paths
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()

class OrgProfilePhotosDeleteRequest(BaseModel):
    """Organization profile photo request model"""
    profile_id      : str = Field(..., description="Organization Profile ID")
    user_id         : int = Field(..., description="ID of the user performing the deletion")
    active_org_id   : int = Field(..., description="Active organization ID")

async def handler(form: OrgProfilePhotosDeleteRequest, db: DBSession):
    """
    Delete user profile photo and clean up S3 files
    """
    try:
        profile_id = form.profile_id
        user_id = form.user_id
        active_org_id = form.active_org_id
        
        # Check if organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
       
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile with ID {profile_id} not found"
            )
        
        # Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        has_permission = True
        if not is_kitsa_admin:
            if active_org_id != org.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Organization does not have access to Organization profile with ID {profile_id}"
                )
            
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not have permission to delete organization profile photo."
            )
        
        
        
        # Check if user currently has any photos in database (S3 keys stored in URL columns)
        has_photos = any([
            org.profile_photo_original_url,
            org.profile_photo_thumbnail_url,
            org.profile_photo_medium_url
        ])
        
        # Even if DB says no photos, we'll clean S3 to handle sync issues
        
        # Update database first to clear photo keys (stored in URL columns)
        photo_data = {
            "profile_photo_original_url": None,
            "profile_photo_thumbnail_url": None,
            "profile_photo_medium_url": None,
        }
        
        await db.execute(
            update(Organization)
            .where(Organization.id == org.id)
            .values(**photo_data)
        )
        
        await db.commit()
        logger.info(f"Successfully cleared photo keys from database for user {user_id}")
        
        # Clean up ALL profile photos from S3 after successful DB update
        # This handles DB/S3 sync issues by deleting everything under org's prefix
        s3_deletion_success = True
        s3_error_details = None
        
        try:
            uploader = MediaUploader()
            s3_deletion_success = uploader.cleanup_old_media(
                scan_prefix=get_s3_paths("org_profile_photo", org_id=org.id).scan_prefix
                # No exclude_keys - delete everything
            )
            logger.info(f"Successfully cleaned up all profile photos for org {org.id}")
        except Exception as s3_error:
            s3_deletion_success = False
            s3_error_details = str(s3_error)
            logger.error(f"Failed to clean up S3 objects: {s3_error}")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile photos deleted successfully",
            data={
                "user_id": user_id,
                "database_cleared": True,
                "database_had_photos": has_photos,
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting photos: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting photos"
        )
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting photos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred deleting your photos"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    delete_request = OrgProfilePhotosDeleteRequest(
        profile_id="demo-org-san-francisco-2eab06",
        user_id=1,
        active_org_id=1
    )

    result = test_handler(handler, delete_request, stage='dev')
    print(result)