import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact

# Set up logging
logger = logging.getLogger(__name__)


async def handler(user_id: int, db: DBSession):
    """
    Get user profile information from User, UserProfile, and UserContact models
    """
    try:
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"User with ID {user_id} not found",
                data={"user_id": user_id, "error": "USER_NOT_FOUND"}
            )
        
        # Fetch profile and contact data
        profile_query = select(UserProfile).where(UserProfile.user_id == user_id)
        contact_query = select(UserContact).where(UserContact.user_id == user_id)
        
        profile_result = await db.execute(profile_query)
        contact_result = await db.execute(contact_query)
        
        profile = profile_result.scalars().first()
        contact = contact_result.scalars().first()
        
        # Build response data
        response_data = {
            "user_id"                       : user_id,
            "name"                          : user.name,
            "profile_photo_original_url"    : user.profile_photo_original_url,
            "profile_photo_thumbnail_url"   : user.profile_photo_thumbnail_url,
            "profile_photo_medium_url"      : user.profile_photo_medium_url,
        }
        
        if profile:
            response_data.update({
                "date_of_birth": profile.date_of_birth,
                "company_name": profile.company_name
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
            data={"user_id": user_id, "error": "DATABASE_ERROR", "details": str(dbe)}
        )
    except Exception as e:
        logger.error(f"Unexpected error fetching profile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred retrieving your profile",
            data={"user_id": user_id, "error": "UNEXPECTED_ERROR", "details": str(e)}
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    user_id = 1
    result = test_handler(handler, user_id, stage='dev')
    print(result)