import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy import update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.models.user_model import User  # Import your User model

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class UserProfileForm(BaseModel):
    """User profile update request model"""
    full_name: Optional[str] = None
    display_name: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    location: Optional[str] = None
    website: Optional[str] = None
    # Add any other profile fields you want to allow updating

async def handler(profile_data: UserProfileForm, user_id: int, db: DBSession):
    """
    Update user profile information
    """
    try:
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Create dict with only non-None values to update
        update_data = {k: v for k, v in profile_data.dict().items() if v is not None}
        
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes to update",
                data={"user_id": user_id}
            )
        
        # Update user profile
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(**update_data)
        )
        await db.commit()
        
        # Get updated user data
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        updated_user = result.scalars().first()
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile updated successfully",
            data={
                "user": {
                    "id": updated_user.id,
                    "full_name": updated_user.full_name,
                    "display_name": updated_user.display_name,
                    "bio": updated_user.bio,
                    "avatar_url": updated_user.avatar_url,
                    "location": updated_user.location,
                    "website": updated_user.website
                }
            }
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = UserProfileForm(
        full_name="John Doe",
        display_name="johndoe",
        bio="This is my bio"
    )
    result = test_handler(handler, request, user_id=1, stage='dev')
    print(result)