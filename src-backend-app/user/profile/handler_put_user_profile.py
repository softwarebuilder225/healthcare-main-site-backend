import logging
from typing import Optional
from datetime import date
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.future import select
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class UserProfileContactForm(BaseModel):
    """User profile update request model"""
    user_id         : int
    name            : Optional[str]  = None

    date_of_birth   : Optional[date] = None
    company_name    : Optional[str] = None

    phone_primary   : Optional[str] = None
    address_line1   : Optional[str] = None
    address_line2   : Optional[str] = None
    city            : Optional[str] = None
    state           : Optional[str] = None
    postal_code     : Optional[str] = None
    country         : Optional[str] = Field(None, description="ISO 3166-3 alpha-3 country code (e.g., USA, CAN, GBR)")

    @field_validator('date_of_birth')
    @classmethod
    def validate_date_of_birth(cls, v):
        if v is None:
            return v
            
        # Check if date is in the future
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future")
            
        # Check if user is at least 18 years old
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18:
            raise ValueError("User must be at least 18 years old")
            
        # Check if date is reasonable (e.g., not too far in the past)
        if age > 120:
            raise ValueError("Please enter a valid date of birth")
            
        return v
    
    @field_validator('country')
    @classmethod
    def validate_country_code(cls, v):
        if v is None:
            return v
            
        # Convert to uppercase for consistency
        v = v.upper()
        
        # Basic validation - 3 character ISO code
        if len(v) != 3 or not v.isalpha():
            raise ValueError("Country must be a valid ISO 3166-3 alpha-3 code (3 letters)") 
               
        return v


async def handler(profile_data: UserProfileContactForm, db: DBSession):
    """
    Update user profile information across User, UserProfile, and UserContact models
    """
    try:
        user_id = profile_data.user_id
        
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        result = await db.execute(user_query)
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Separate data for each model
        user_data = {}
        profile_model_data = {}  # Renamed to avoid confusion
        contact_data = {}
        
        # Extract model-specific fields from request
        form_dict = profile_data.model_dump(exclude_unset=True)
        
        # Map fields to their respective models
        field_mapping = {
            'user_data': ['name'],
            'profile_model_data': ['date_of_birth', 'company_name'],
            'contact_data': ['phone_primary', 'address_line1', 'address_line2', 
                             'city', 'state', 'postal_code', 'country']
        }

        # Populate the model dictionaries with non-None values
        for model_dict_name, fields in field_mapping.items():
            for field in fields:
                if field in form_dict and form_dict[field] is not None:
                    locals()[model_dict_name][field] = form_dict[field]
        
        # Update user if data exists
        if user_data:
            await db.execute(
                update(User)
                .where(User.id == user_id)
                .values(**user_data)
            )
            
        # More efficient upsert using SQLAlchemy's merge
        if profile_model_data:
            profile_model_data['user_id'] = user_id
            profile_instance = UserProfile(**profile_model_data)
            await db.merge(profile_instance)
                
        # Upsert to UserContact
        if contact_data:
            contact_data['user_id'] = user_id
            contact_instance = UserContact(**contact_data)
            await db.merge(contact_instance)

        # Commit all changes
        await db.commit()
        
        # Fetch updated data for response
        updated_user_query      = select(User).where(User.id == user_id)
        updated_profile_query   = select(UserProfile).where(UserProfile.user_id == user_id)
        updated_contact_query   = select(UserContact).where(UserContact.user_id == user_id)
        
        updated_user_result     = await db.execute(updated_user_query)
        updated_profile_result  = await db.execute(updated_profile_query)
        updated_contact_result  = await db.execute(updated_contact_query)
        
        updated_user    = updated_user_result.scalars().first()
        updated_profile = updated_profile_result.scalars().first()
        updated_contact = updated_contact_result.scalars().first()
        
        # Build response data
        response_data = {
            "user_id": user_id,
            "name": updated_user.name if updated_user else None
        }
        
        if updated_profile:
            response_data.update({
                "date_of_birth" : updated_profile.date_of_birth,
                "company_name"  : updated_profile.company_name
            })
            
        if updated_contact:
            response_data.update({
                "phone_primary" : updated_contact.phone_primary,
                "address_line1" : updated_contact.address_line1,
                "address_line2" : updated_contact.address_line2,
                "city"          : updated_contact.city,
                "state"         : updated_contact.state,
                "postal_code"   : updated_contact.postal_code,
                "country"       : updated_contact.country
            })
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Profile updated successfully",
            data=response_data
        )
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating profile: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while processing your request"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred processing your request"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    profile_data = UserProfileContactForm(
        user_id=1,
        name="John Doe",
        date_of_birth= "1990-01-01",
        company_name="Kitsa",
        phone_primary="+1234567890",
        address_line1="123 Main St",
        city="San Francisco",
        state="CA",
        postal_code="94105",
        country="USA"
    )
    result = test_handler(handler, profile_data, stage='dev')
    print(result)