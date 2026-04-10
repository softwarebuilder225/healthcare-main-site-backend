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

    is_profile_visible : Optional[bool] = None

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
        
        # Fetch user, profile, and contact in a single transaction
        user_query = select(User).where(User.id == user_id)
        profile_query = select(UserProfile).where(UserProfile.user_id == user_id)
        contact_query = select(UserContact).where(UserContact.user_id == user_id)
        
        user_result = await db.execute(user_query)
        profile_result = await db.execute(profile_query)
        contact_result = await db.execute(contact_query)
        
        user = user_result.scalars().first()
        existing_profile = profile_result.scalars().first()
        existing_contact = contact_result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Separate data for each model
        user_data = {}
        profile_data_dict = {}
        contact_data_dict = {}
        
        # Extract model-specific fields from request
        form_dict = profile_data.model_dump(exclude_unset=True)
        
        # Map fields to their respective models
        field_mapping = {
            'user_data': ['name'],
            'profile_data_dict': ['date_of_birth', 'company_name', 'is_profile_visible'],
            'contact_data_dict': ['phone_primary', 'address_line1', 'address_line2', 
                             'city', 'state', 'postal_code', 'country']
        }

        # Populate the model dictionaries with non-None values
        for model_dict_name, fields in field_mapping.items():
            for field in fields:
                if field in form_dict and form_dict[field] is not None:
                    locals()[model_dict_name][field] = form_dict[field]

        # Prepare changes - collect all statements to execute
        statements = []
        
        # Update user if data exists
        if user_data:
            statements.append(
                update(User)
                .where(User.id == user_id)
                .values(**user_data)
            )
        
        # Handle profile update or insert
        if profile_data_dict:
            if existing_profile:
                statements.append(
                    update(UserProfile)
                    .where(UserProfile.user_id == user_id)
                    .values(**profile_data_dict)
                )
            else:
                profile_data_dict['user_id'] = user_id
                new_profile = UserProfile(**profile_data_dict)
                db.add(new_profile)
        
        # Handle contact update or insert
        if contact_data_dict:
            if existing_contact:
                statements.append(
                    update(UserContact)
                    .where(UserContact.user_id == user_id)
                    .values(**contact_data_dict)
                )
            else:
                contact_data_dict['user_id'] = user_id
                new_contact = UserContact(**contact_data_dict)
                db.add(new_contact)

        # Execute all update statements
        for statement in statements:
            await db.execute(statement)

        # Commit all changes
        await db.commit()
        
        # Build response data using the submitted values rather than querying again
        response_data = {
            "user_id": user_id,
            "name": user_data.get("name") or user.name
        }
        
        # Add profile data to response
        if existing_profile or profile_data_dict:
            response_data.update({
                "date_of_birth": profile_data_dict.get("date_of_birth") or 
                                 (existing_profile.date_of_birth if existing_profile else None),
                "company_name": profile_data_dict.get("company_name") or 
                                (existing_profile.company_name if existing_profile else None)
            })
        
        # Add contact data to response
        if existing_contact or contact_data_dict:
            contact_fields = ['phone_primary', 'address_line1', 'address_line2', 
                             'city', 'state', 'postal_code', 'country']
            for field in contact_fields:
                response_data[field] = contact_data_dict.get(field) or (
                    getattr(existing_contact, field) if existing_contact else None
                )
        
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
        user_id=4,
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