import logging
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)

# Get application settings
settings = get_settings()


class GetProfileForm(BaseModel):
    user_id:    int             = Field(..., description="User ID - Added by system")
    is_owner:   Optional[bool]  = Field(False, description="Whether the requester is the owner of the data - Added by system")


async def handler(request: GetProfileForm, db: DBSession):
    """
    Get user profile information from User, UserProfile, and UserContact models
    """
    try:
        # Check if user exists
        user_query = select(User).where(User.id == request.user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User with ID {request.user_id} not found",
                data={"user_id": request.user_id, "error": "USER_NOT_FOUND"}
            )
        
        # Fetch profile and contact data
        profile_query = select(UserProfile).where(UserProfile.user_id == request.user_id)
        contact_query = select(UserContact).where(UserContact.user_id == request.user_id)
        
        profile_result = await db.execute(profile_query)
        contact_result = await db.execute(contact_query)
        
        profile = profile_result.scalars().first()
        contact = contact_result.scalars().first()

        # Check profile visibility if requester is not the owner
        if not request.is_owner:
            if not profile or not profile.is_profile_visible:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="User profile is not visible",
                    data=None
                )
        
        # Build response data with dynamically generated URLs from stored S3 keys
        response_data = {
            "user_id": request.user_id,
            "name": user.name,
            # Generate URLs dynamically from stored S3 keys (in URL columns)
            "profile_photo_original_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_original_url) 
                if user.profile_photo_original_url else None
            ),
            "profile_photo_thumbnail_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_thumbnail_url)
                if user.profile_photo_thumbnail_url else None
            ),
            "profile_photo_medium_url": (
                settings.s3_key_to_datastore_url(user.profile_photo_medium_url)
                if user.profile_photo_medium_url else None
            ),
        }
        
        if profile:
            response_data.update({
                "date_of_birth": profile.date_of_birth,
                "company_name": profile.company_name,
                "is_profile_visible": profile.is_profile_visible,
            })
            
        if contact:
            response_data.update({
                "phone_primary": contact.phone_primary,
                "address_line1": contact.address_line1,
                "address_line2": contact.address_line2,
                "city": contact.city,
                "state": contact.state,
                "postal_code": contact.postal_code,
                "country": contact.country
            })
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile retrieved successfully",
            data=response_data
        )
    
    except SQLAlchemyError as dbe:
        logger.error(f"Database error fetching profile: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while retrieving your profile",
            data={"user_id": request.user_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        logger.error(f"Unexpected error fetching profile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving your profile",
            data={"user_id": request.user_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    request = GetProfileForm(user_id=1, is_owner=True)
    result = test_handler(handler, request, stage='dev')
    print(result)
