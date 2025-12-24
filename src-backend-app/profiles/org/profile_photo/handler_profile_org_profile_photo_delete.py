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
from common.utils.utils_photos import delete_s3_objects, list_profile_objects, get_org_profile_prefix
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
            return StandardResponse(
                status=ResponseStatus.FAILURE,
                message=f"Profile with ID {profile_id} not found"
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
        
        # List all existing profile photo objects in S3 (independent check)
        org_prefix = get_org_profile_prefix(org.id)
        existing_objects = list_profile_objects(org_prefix)
        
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
            update(Organization)
            .where(Organization.id == org.id)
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
    
    delete_request = OrgProfilePhotosDeleteRequest(
        profile_id="example-org",
        user_id=33,
        active_org_id=7
    )

    result = test_handler(handler, delete_request, stage='dev')
    print(result)