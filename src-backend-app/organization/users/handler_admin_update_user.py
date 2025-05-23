import logging
from fastapi import HTTPException, status
from typing import Optional, Dict, Any
from datetime import date
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User, UserProfile, UserContact

# Import permission check
from organization.users.handler_manage_org_users import check_permissions

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class AdminUpdateUserForm(BaseModel):
    """Admin user update request model"""
    # User fields
    name: Optional[str] = Field(None, description="User's display name")
    email: Optional[EmailStr] = Field(None, description="User's email address")
    is_email_verified: Optional[bool] = Field(None, description="Whether email is verified")
    
    # Profile fields
    date_of_birth: Optional[date] = Field(None, description="User's date of birth")
    company_name: Optional[str] = Field(None, description="User's company or organization name")
    
    # Contact fields
    phone_primary: Optional[str] = Field(None, description="Primary contact phone number")
    address_line1: Optional[str] = Field(None, description="Address line 1")
    address_line2: Optional[str] = Field(None, description="Address line 2")
    city: Optional[str] = Field(None, description="City")
    state: Optional[str] = Field(None, description="State/Province")
    postal_code: Optional[str] = Field(None, description="Postal/ZIP code")
    country: Optional[str] = Field(None, description="Country")
    
    # Added by system, not from request
    target_user_id: int = Field(None, description="ID of user to update - Added by system")
    updated_by_user_id: int = Field(None, description="ID of admin making the update - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "John Doe",
                "email": "john.doe@example.com",
                "is_email_verified": True,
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


async def handler(user_data: AdminUpdateUserForm, db: DBSession):
    """
    Admin update of a user's profile information.
    Only Kitsa admins or superadmins can update any user.
    Superadmins can only be updated by other superadmins.
    """
    try:
        admin_user_id = user_data.updated_by_user_id
        target_user_id = user_data.target_user_id
        
        # Check if target user exists
        target_user_query = select(User).where(User.id == target_user_id)
        target_user_result = await db.execute(target_user_query)
        target_user = target_user_result.scalars().first()
        
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {target_user_id} not found"
            )
        
        # Check if admin has appropriate permissions
        # Find Kitsa organization
        kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
        kitsa_result = await db.execute(kitsa_org_query)
        kitsa_org = kitsa_result.scalars().first()
        
        if not kitsa_org:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Kitsa organization not found in the system"
            )
        
        # Check if admin user is Kitsa admin/superadmin
        admin_check_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == admin_user_id,
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
            )
        )
        admin_check_result = await db.execute(admin_check_query)
        admin_member = admin_check_result.scalars().first()
        
        if not admin_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update user profiles. Kitsa admin or higher role required."
            )
        
        # Check if target user is a superadmin (only superadmins can update superadmins)
        target_kitsa_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == target_user_id,
                OrganizationMember.role == OrganizationRoleType.SUPERADMIN
            )
        )
        target_kitsa_result = await db.execute(target_kitsa_query)
        target_is_superadmin = target_kitsa_result.scalars().first()
        
        if target_is_superadmin and admin_member.role != OrganizationRoleType.SUPERADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only superadmins can update superadmin user profiles"
            )
        
        # Proceed with update - separate data into user, profile, and contact models
        user_update_data = {}
        profile_update_data = {}
        contact_update_data = {}
        
        # Extract fields for each model
        if user_data.name is not None:
            user_update_data["name"] = user_data.name
        
        if user_data.email is not None:
            user_update_data["email"] = user_data.email
        
        if user_data.is_email_verified is not None:
            user_update_data["is_email_verified"] = user_data.is_email_verified
        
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