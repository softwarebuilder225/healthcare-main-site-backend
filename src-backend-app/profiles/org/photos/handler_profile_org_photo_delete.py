import logging
from typing import List
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import and_, update, asc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMedia
from common.sqlalchemy_models.sites.enums import MediaType
from common.media.storage import S3MediaStorage
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class OrgPhotoDeleteRequest(BaseModel):
    """Organization photo delete request model"""
    profile_id      : str = Field(..., description="Organization Profile ID")
    photo_id        : int = Field(..., description="Photo ID to delete")
    user_id         : int = Field(..., description="User ID")
    active_org_id   : int = Field(..., description="Active organization ID")


class OrgPhotosDeleteAllRequest(BaseModel):
    """Delete all organization photos request model"""
    profile_id      : str = Field(..., description="Organization Profile ID")
    user_id         : int = Field(..., description="User ID")
    active_org_id   : int = Field(..., description="Active organization ID")


async def handler(request: OrgPhotoDeleteRequest, db: DBSession):
    """
    Delete organization photo and clean up S3 files
    """
    try:
        profile_id = request.profile_id
        photo_id = request.photo_id
        user_id = request.user_id
        active_org_id = request.active_org_id
        
        # Validate organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        organization = org_result.scalars().first()
        
        if not organization:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data={"profile_id": profile_id, "error": "ORG_NOT_FOUND"}
            )
        
        # Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin:
            if active_org_id != organization.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data={"profile_id": profile_id, "error": "NO_ACCESS"}
                )
            
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to delete organization photos. Organization admin or superadmin role required.",
                    data={"profile_id": profile_id, "error": "NO_PERMISSION"}
                )
        
        # Find the specific photo by media_order (which stores photo_id 1-10)
        photo_query = select(OrganizationMedia).where(
            and_(
                OrganizationMedia.media_order == photo_id,
                OrganizationMedia.org_id == organization.id,
                OrganizationMedia.media_type == MediaType.PHOTO
            )
        )
        photo_result = await db.execute(photo_query)
        photo = photo_result.scalars().first()
        
        if not photo:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Photo with ID {photo_id} not found for this organization",
                data={"org_id": organization.id, "photo_id": photo_id, "error": "PHOTO_NOT_FOUND"}
            )
        
        # Get the media_order (photo slot 1-10) from the database record
        media_order = photo.media_order
        
        # Check if this is the primary photo (need to auto-promote another if so)
        was_primary = photo.is_primary or False
        
        # Store photo ID before deletion (for query exclusion)
        deleted_photo_id = photo.id
        
        # Find all S3 objects for this photo slot (media_order)
        storage = S3MediaStorage()
        access_level = "public"  # Organization photos are always public
        org_photos_prefix = f"{access_level}/org_photos/{organization.id}/"
        all_org_objects = storage.list_objects(org_photos_prefix)
        
        # Filter objects for this specific media_order (photo slot)
        objects_to_delete = []
        for obj_key in all_org_objects:
            if obj_key.startswith(org_photos_prefix):
                # Get the part after the org_photos_prefix
                suffix = obj_key[len(org_photos_prefix):]
                path_parts = suffix.split('/')
                
                # Expected structure: {photo_id}/{upload_key}/photo_*.webp
                if len(path_parts) >= 2:
                    try:
                        obj_photo_id = int(path_parts[0])
                        if obj_photo_id == media_order:
                            objects_to_delete.append(obj_key)
                    except (ValueError, IndexError):
                        continue
        
        # Delete photo record from database
        await db.delete(photo)
        
        # If this was the primary photo, auto-promote the first remaining photo
        new_primary_photo_id = None
        if was_primary:
            # Find remaining photos ordered by media_order (exclude the one being deleted)
            remaining_photos_query = select(OrganizationMedia).where(
                and_(
                    OrganizationMedia.org_id == organization.id,
                    OrganizationMedia.media_type == MediaType.PHOTO,
                    OrganizationMedia.id != deleted_photo_id  # Exclude the photo we're deleting
                )
            ).order_by(asc(OrganizationMedia.media_order))
            
            remaining_photos_result = await db.execute(remaining_photos_query)
            remaining_photos = remaining_photos_result.scalars().all()
            
            if remaining_photos:
                # First, unset any existing primaries (defensive: handles edge case of multiple primaries)
                await db.execute(
                    update(OrganizationMedia)
                    .where(
                        and_(
                            OrganizationMedia.org_id == organization.id,
                            OrganizationMedia.media_type == MediaType.PHOTO,
                            OrganizationMedia.id != deleted_photo_id,
                            OrganizationMedia.is_primary == True
                        )
                    )
                    .values(is_primary=False)
                )
                
                # Then promote the first remaining photo to primary
                new_primary = remaining_photos[0]
                await db.execute(
                    update(OrganizationMedia)
                    .where(OrganizationMedia.id == new_primary.id)
                    .values(is_primary=True)
                )
                new_primary_photo_id = new_primary.media_order
                logger.info(f"Auto-promoted photo {new_primary_photo_id} (media_order {new_primary_photo_id}) to primary after deleting primary photo {photo_id}")
            else:
                logger.info(f"Deleted primary photo {photo_id}, but no remaining photos to promote")
        
        await db.commit()
        logger.info(f"Successfully deleted photo {photo_id} from database for organization {organization.id}")
        
        # Independent S3 cleanup
        s3_deletion_success = True
        s3_error_details = None
        
        if objects_to_delete:
            try:
                logger.info(f"Deleting {len(objects_to_delete)} S3 objects for photo {photo_id}")
                storage.delete_objects(objects_to_delete)
                logger.info(f"Successfully deleted {len(objects_to_delete)} S3 objects")
            except Exception as s3_error:
                s3_deletion_success = False
                s3_error_details = str(s3_error)
                logger.error(f"Failed to delete S3 objects: {s3_error}")
        else:
            logger.info(f"No S3 objects found to delete for photo {photo_id} (media_order: {media_order})")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization photo deleted successfully",
            data={
                "org_id": organization.id,
                "org_uq_id": organization.org_uq_id,
                "photo_id": photo_id,
                "media_order": media_order,
                "was_primary": was_primary,
                "new_primary_photo_id": new_primary_photo_id,
                "database_deleted": True,
                "s3_objects_found": len(objects_to_delete),
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting organization photo: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting photo",
            data={"profile_id": profile_id, "photo_id": photo_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting organization photo: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred deleting the organization photo",
            data={"profile_id": profile_id, "photo_id": photo_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


async def delete_all_org_photos_handler(request: OrgPhotosDeleteAllRequest, db: DBSession):
    """
    Delete all organization photos and clean up S3 files
    """
    try:
        profile_id = request.profile_id
        user_id = request.user_id
        active_org_id = request.active_org_id
        
        # Validate organization exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        organization = org_result.scalars().first()
        
        if not organization:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data={"profile_id": profile_id, "error": "ORG_NOT_FOUND"}
            )
        
        # Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        if not is_kitsa_admin:
            if active_org_id != organization.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data={"profile_id": profile_id, "error": "NO_ACCESS"}
                )
            
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to delete organization photos. Organization admin or superadmin role required.",
                    data={"profile_id": profile_id, "error": "NO_PERMISSION"}
                )
        
        # Get all photos for the organization
        photos_query = select(OrganizationMedia).where(
            and_(
                OrganizationMedia.org_id == organization.id,
                OrganizationMedia.media_type == MediaType.PHOTO
            )
        )
        photos_result = await db.execute(photos_query)
        photos = photos_result.scalars().all()
        
        if not photos:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No photos to delete",
                data={"org_id": organization.id, "deleted_photos_count": 0, "deleted_objects_count": 0}
            )
        
        # Get all S3 objects for this organization
        storage2 = S3MediaStorage()
        access_level = "public"  # Organization photos are always public
        org_photos_prefix = f"{access_level}/org_photos/{organization.id}/"
        all_objects = storage2.list_objects(org_photos_prefix)
        
        # Delete all photo records from database
        for photo in photos:
            await db.delete(photo)
        
        await db.commit()
        logger.info(f"Successfully deleted {len(photos)} photos from database for organization {organization.id}")
        
        # Independent S3 cleanup
        s3_deletion_success = True
        s3_error_details = None
        
        if all_objects:
            try:
                logger.info(f"Deleting {len(all_objects)} S3 objects for organization {organization.id}")
                storage2.delete_objects(all_objects)
                logger.info(f"Successfully deleted {len(all_objects)} S3 objects")
            except Exception as s3_error:
                s3_deletion_success = False
                s3_error_details = str(s3_error)
                logger.error(f"Failed to delete S3 objects: {s3_error}")
        else:
            logger.info(f"No S3 objects found to delete for organization {organization.id}")
        
        # Return success response with detailed status
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="All organization photos deleted successfully",
            data={
                "org_id": organization.id,
                "org_uq_id": organization.org_uq_id,
                "deleted_photos_count": len(photos),
                "database_deleted": True,
                "s3_objects_found": len(all_objects),
                "s3_deletion_success": s3_deletion_success,
                "s3_error": s3_error_details
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting all organization photos: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting photos",
            data={"profile_id": profile_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting all organization photos: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred deleting the organization photos",
            data={"profile_id": profile_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test deleting a specific photo
    delete_request = OrgPhotoDeleteRequest(
        profile_id="kitsa",
        photo_id=1,
        user_id=1,
        active_org_id=1
    )
    
    print("🧪 Testing Organization Photo Delete Handler")
    print("=" * 50)
    result = test_handler(handler, delete_request, stage='dev')
    print(result)
    
    # print("\n🧪 Testing Delete All Organization Photos Handler")
    # print("=" * 50)
    # delete_all_request = OrgPhotosDeleteAllRequest(
    #     profile_id="example-org",
    #     user_id=43,
    #     active_org_id=7
    # )
    # result2 = test_handler(delete_all_org_photos_handler, delete_all_request, stage='dev')
    # print(result2)
