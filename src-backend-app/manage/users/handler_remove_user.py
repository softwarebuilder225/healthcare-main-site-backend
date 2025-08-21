import logging
from fastapi import HTTPException, status
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact
from common.utils.util_user_permissions import check_kitsa_admin_status


# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class RemoveUserForm(BaseModel):
    """Admin user removal request model"""
    # Added by system, not from request
    target_user_id      : int                = Field(None, description="ID of user to remove - Added by system")
    user_id             : int                = Field(None, description="ID of admin making the removal - Added by system")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                
            }
        }
    }


async def handler(remove_data: RemoveUserForm, db: DBSession):
    """
    Admin removal of a user from the system.
    Only Kitsa admins or superadmins can remove users.
    Superadmins cannot be removed by other users.
    """
    try:
        admin_user_id   = remove_data.user_id
        target_user_id  = remove_data.target_user_id
        
        # Check if target user exists
        target_user_query   = select(User).where(User.id == target_user_id)
        target_user_result  = await db.execute(target_user_query)
        target_user         = target_user_result.scalars().first()
        
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} not found"
            )
        
        # Check if target user is a Kitsa superadmin
        is_target_kitsa_admin, is_target_kitsa_superadmin = await check_kitsa_admin_status(target_user_id, db)
        
        # SECURITY RULE: Only Kitsa superadmins can remove their own profile
        if is_target_kitsa_superadmin:
            # If target is a Kitsa superadmin, only they can remove themselves
            if admin_user_id != target_user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Kitsa superadmin profiles can only be removed by the superadmin themselves"
                )
        else:
            # Check user admin status
            is_admin, is_superadmin = await check_kitsa_admin_status(admin_user_id, db)
            
            if not (is_admin or is_superadmin):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to remove users."
                )
        
        # Prevent admin from removing themselves (unless they're a superadmin removing themselves)
        if admin_user_id == target_user_id and not is_target_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot remove your own account. Please contact another administrator."
            )
        
        # Proceed with user removal - delete in reverse dependency order
        
        # 1. Delete UserContact records
        contact_delete_stmt = delete(UserContact).where(UserContact.user_id == target_user_id)
        await db.execute(contact_delete_stmt)
        
        # 2. Delete UserProfile records
        profile_delete_stmt = delete(UserProfile).where(UserProfile.user_id == target_user_id)
        await db.execute(profile_delete_stmt)
        
        # 3. Delete User record (this will cascade to other related tables)
        user_delete_stmt = delete(User).where(User.id == target_user_id)
        await db.execute(user_delete_stmt)
        
        # Commit all changes
        await db.commit()
        
        logger.info(f"User {target_user_id} (email: {target_user.email}) was removed by admin {admin_user_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"User {target_user.email} has been completely removed from the system",
            data={
                "removed_user_id": target_user_id,
                "removed_user_email": target_user.email,
                "removed_by_admin_id": admin_user_id,
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error removing user: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while removing user"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error removing user: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while removing user"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = RemoveUserForm(
        user_id=5,
        target_user_id=1,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
