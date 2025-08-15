import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact
from common.sqlalchemy_models.user.org import Organization, OrganizationMember

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class GetUserForm(BaseModel):
    """Get user profile request model"""
    user_id         : int = Field(..., description="ID of user making the request")
    target_user_id  : int = Field(..., description="ID of user whose profile to retrieve")
    org_id          : int = Field(..., description="Organization ID")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "target_user_id": 2,
                "org_id": 1
            }
        }
    }


async def handler(form: GetUserForm, db: DBSession):
    """
    Get user profile information from User, UserProfile, and UserContact models
    Only for users who belong to the specified organization
    """
    try:
        user_id = form.user_id
        target_user_id = form.target_user_id
        org_id = form.org_id
        
        # Single query to check if target user exists and is a member of the organization
        # Also get all the necessary data in one go
        user_membership_query = select(
            User.id,
            User.name,
            User.email,
            User.is_email_verified,
            Organization.id.label('org_id'),
            Organization.name.label('org_name'),
            OrganizationMember.role
        ).join(
            OrganizationMember,
            and_(
                OrganizationMember.user_id == User.id,
                OrganizationMember.org_id == org_id
            )
        ).join(
            Organization,
            Organization.id == OrganizationMember.org_id
        ).where(
            User.id == target_user_id
        )
        
        result = await db.execute(user_membership_query)
        user_data = result.first()
        
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"User with ID {target_user_id} is not a member of the current active organization"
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
            "user_id": user_data.id,
            "name": user_data.name,
            "email": user_data.email,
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
            detail="Database error occurred while retrieving profile"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error fetching profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving profile"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = GetUserForm(
        user_id=1,
        target_user_id=1,
        org_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)
