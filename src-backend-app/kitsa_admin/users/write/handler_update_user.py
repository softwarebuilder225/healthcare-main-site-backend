import logging
import re
from fastapi import HTTPException, status
from typing import Optional, Dict, Any
from datetime import date
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact
from common.utils.util_user_permissions import check_kitsa_admin_status
from common.cache.route_cache import invalidate_cache_for_entities


# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class UpdateUserForm(BaseModel):
    """Admin user update request model"""
    # User fields
    name                : Optional[str]      = Field(None, description="User's display name")
    profile_id          : Optional[str]      = Field(None, description="User profile ID (URL slug)")

    # Profile fields
    date_of_birth       : Optional[date]     = Field(None, description="User's date of birth")
    company_name        : Optional[str]      = Field(None, description="User's company or organization name")

    # Contact fields
    phone_primary       : Optional[str]      = Field(None, description="Primary contact phone number")
    address_line1       : Optional[str]      = Field(None, description="Address line 1")
    address_line2       : Optional[str]      = Field(None, description="Address line 2")
    city                : Optional[str]      = Field(None, description="City")
    state               : Optional[str]      = Field(None, description="State/Province")
    postal_code         : Optional[str]      = Field(None, description="Postal/ZIP code")
    country             : Optional[str]      = Field(None, description="ISO 3166-3 alpha-3 country code (e.g., USA, CAN, GBR)")

    # Added by system, not from request
    target_user_id      : int                = Field(None, description="ID of user to update - Added by system")
    user_id             : int                = Field(None, description="ID of admin making the update - Added by system")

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

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "John Doe",
                "date_of_birth": "1990-01-01",
                "company_name": "Example Corp",
                "phone_primary": "+12345678901",
                "address_line1": "123 Main St",
                "address_line2": "Apt 4B",
                "city": "San Francisco",
                "state": "CA", 
                "postal_code": "94105",
                "country": "USA"
            }
        }
    }


async def handler(user_data: UpdateUserForm, db: DBSession):
    """
    Admin update of a user's profile information.
    Only Kitsa admins or superadmins can update any user.
    Superadmins can only be updated by other superadmins.
    """
    try:
        admin_user_id   = user_data.user_id
        target_user_id  = user_data.target_user_id
        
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
        
        # SECURITY RULE 3: Only Kitsa superadmins can update their own profile
        if is_target_kitsa_superadmin:
            # If target is a Kitsa superadmin, only they can update their own profile
            if admin_user_id != target_user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Kitsa superadmin profiles can only be updated by the superadmin themselves"
                )
        else:
            # Check user admin status
            is_admin, is_superadmin = await check_kitsa_admin_status(admin_user_id, db)
            
            if not (is_admin or is_superadmin):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have permission to update user profiles."
                )
        
        
        # Proceed with update - separate data into user, profile, and contact models
        user_update_data = {}
        profile_update_data = {}
        contact_update_data = {}
        
        # Extract fields for each model
        if user_data.name is not None:
            user_update_data["name"] = user_data.name

        if user_data.profile_id is not None:
            new_profile_id = user_data.profile_id
            # Validate slug format (same rules as self-service endpoint)
            if not re.match(r'^[a-zA-Z0-9_-]+$', new_profile_id):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Profile ID can only contain alphanumeric characters, hyphens, and underscores"
                )
            # Check uniqueness — reject if another user already owns this slug
            dup_result = await db.execute(
                select(User).where(User.profile_id == new_profile_id, User.id != target_user_id)
            )
            if dup_result.scalars().first():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Profile ID '{new_profile_id}' is already in use by another user"
                )
            user_update_data["profile_id"] = new_profile_id

        if user_data.date_of_birth is not None:
            profile_update_data["date_of_birth"] = user_data.date_of_birth
        
        if user_data.company_name is not None:
            profile_update_data["company_name"] = user_data.company_name
        
        contact_fields = ["phone_primary", "address_line1", "address_line2",
                         "city", "state", "postal_code", "country"]

        for field in contact_fields:
            value = getattr(user_data, field, None)
            if value is not None:
                contact_update_data[field] = value
        
        # Update user model if needed
        if user_update_data:
            user_update_stmt = update(User).where(User.id == target_user_id).values(**user_update_data)
            await db.execute(user_update_stmt)
        
        # Check if profile exists, create if needed
        if profile_update_data:
            profile_query = select(UserProfile).where(UserProfile.user_id == target_user_id)
            profile_result = await db.execute(profile_query)
            profile = profile_result.scalars().first()
            
            if profile:
                profile_update_stmt = update(UserProfile).where(UserProfile.user_id == target_user_id).values(**profile_update_data)
                await db.execute(profile_update_stmt)
            else:
                profile_update_data["user_id"] = target_user_id
                new_profile = UserProfile(**profile_update_data)
                db.add(new_profile)
        
        # Check if contact exists, create if needed
        if contact_update_data:
            contact_query = select(UserContact).where(UserContact.user_id == target_user_id)
            contact_result = await db.execute(contact_query)
            contact = contact_result.scalars().first()
            
            if contact:
                contact_update_stmt = update(UserContact).where(UserContact.user_id == target_user_id).values(**contact_update_data)
                await db.execute(contact_update_stmt)
            else:
                contact_update_data["user_id"] = target_user_id
                new_contact = UserContact(**contact_update_data)
                db.add(new_contact)
        
        # Commit all changes
        await db.commit()

        # Invalidate user profile cache — invalidate by the OLD profile_id and user_uq_id
        # captured before the update so stale keys are evicted regardless of slug changes.
        try:
            await invalidate_cache_for_entities(
                keys=["profile/user/info"],
                invalidation_params={"profile_id": target_user.profile_id},
            )
            await invalidate_cache_for_entities(
                keys=["profile/user/qr_redirect"],
                invalidation_params={"user_uq_id": target_user.user_uq_id},
            )
        except Exception as cache_err:
            logger.warning(f"Cache invalidation error after admin user update: {cache_err}")

        # Get updated user data for response
        updated_user_query = select(User).where(User.id == target_user_id)
        updated_user_result = await db.execute(updated_user_query)
        updated_user = updated_user_result.scalars().first()

        updated_profile_query = select(UserProfile).where(UserProfile.user_id == target_user_id)
        updated_profile_result = await db.execute(updated_profile_query)
        updated_profile = updated_profile_result.scalars().first()

        updated_contact_query = select(UserContact).where(UserContact.user_id == target_user_id)
        updated_contact_result = await db.execute(updated_contact_query)
        updated_contact = updated_contact_result.scalars().first()

        # Build response data
        response_data = {
            "id": updated_user.id,
            "email": updated_user.email,
            "name": updated_user.name,
            "is_email_verified": updated_user.is_email_verified
        }
        
        if updated_profile:
            response_data.update({
                "profile": {
                    "date_of_birth": updated_profile.date_of_birth,
                    "company_name": updated_profile.company_name
                }
            })
        
        if updated_contact:
            response_data.update({
                "contact": {
                    "phone_primary": updated_contact.phone_primary,
                    "address_line1": updated_contact.address_line1,
                    "address_line2": updated_contact.address_line2,
                    "city": updated_contact.city,
                    "state": updated_contact.state,
                    "postal_code": updated_contact.postal_code,
                    "country": updated_contact.country
                }
            })
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User profile updated successfully",
            data=response_data
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating user profile: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating user profile"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating user profile: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating user profile"
        )
    


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateUserForm(
        user_id = 5,
        target_user_id=1,
        name= "Rohit Banga",
        date_of_birth= "1992-02-02",
        company_name= "Tech Solutions Inc.",
        phone_primary= "+1234567890",
        address_line1= "456 Elm St",
        address_line2= "Suite 300",
        city= "Los Angeles",
        state= "CA",
        postal_code= "90001",
        country= "USA"      

    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)