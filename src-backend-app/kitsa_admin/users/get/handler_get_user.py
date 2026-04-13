import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact

# Set up logging
logger = logging.getLogger(__name__)


async def handler(target_user_id: int, db: DBSession):
    """
    Get user profile information from User, UserProfile, and UserContact models
    """
    try:
        # Check if user exists
        user_query = select(User).where(User.id == target_user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} not found"
            )
        
        # Fetch profile and contact data
        profile_query = select(UserProfile).where(UserProfile.user_id == target_user_id)
        contact_query = select(UserContact).where(UserContact.user_id == target_user_id)
        
        profile_result = await db.execute(profile_query)
        contact_result = await db.execute(contact_query)
        
        profile = profile_result.scalars().first()
        contact = contact_result.scalars().first()
        
        # Build response data
        response_data = {
            "user_id": user.id,
            "user_uq_id": user.user_uq_id,
            "profile_id": user.profile_id,
            "name": user.name,
            "email": user.email,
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
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving your profile"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error fetching profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving your profile"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    target_user_id = 1
    result = test_handler(handler, target_user_id, stage='dev')
    print(result)
