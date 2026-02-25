import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, Dict
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from profiles.common.validation.contact_info_models import ContactEntry, contact_info_dict_to_serializable
from common.sqlalchemy_models.user.org import  OrganizationContact,Organization
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Define update request model
class UpdateOrgContactForm(BaseModel):
    """Organization contact update request model"""
    website_url             : Optional[str] = Field(None, max_length=512, description="Website URL")
    phone                   : Optional[str] = Field(None, max_length=50, description="Phone number")
    email                   : Optional[EmailStr] = Field(None, description="Email address")
    primary_contact_info    : Optional[Dict[str, ContactEntry]] = Field(None, description="Primary contact information: {\"0\": {\"name\", \"role\", \"email\", \"phone\"}, ...}")
    secondary_contact_info  : Optional[Dict[str, ContactEntry]] = Field(None, description="Secondary contact information: {\"0\": {\"name\", \"role\", \"email\", \"phone\"}, ...}")
    
    # System fields - will be set by the route handler
    user_id                 : Optional[int] = Field(None, description="User ID making the request - Added by system")
    profile_id              : Optional[str] = Field(None, description="Profile ID - Added by system")
    active_org_id           : Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "website_url": "https://example-hospital.com",
                "phone": "+1-555-123-4567",
                "email": "contact@example-hospital.com",
                "primary_contact_info": {
                    "0": {
                        "name": "Dr. John Smith",
                        "role": "Principal Investigator",
                        "email": "j.smith@example-hospital.com",
                        "phone": "15551234567"
                    }
                },
                "secondary_contact_info": {
                    "0": {
                        "name": "Jane Doe",
                        "role": "Research Coordinator",
                        "email": "j.doe@example-hospital.com",
                        "phone": "15551234568"
                    }
                }
            }
        }
    }


async def handler(contact_data: UpdateOrgContactForm, db: DBSession):
    """
    Update/create contact information for an organization.
    Organization admins/superadmins can update their own organization.
    Kitsa admins/superadmins can update any organization.
    """
    try:
        user_id = contact_data.user_id
        active_org_id = contact_data.active_org_id
        profile_id = contact_data.profile_id

        # 1. Check if the org exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data=None
            )

        # 2. Check if user is a Kitsa admin/superadmin (they can update any organization)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # Check if the user's active org matches the target organization
            if active_org_id != org.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update organization contact information. Organization admin or superadmin role required.",
                    data=None
                )

        # 3. Prepare update data - include fields that should be set to NULL explicitly
        update_data = {}
        
        # Always include all fields in the update, allowing for explicit NULL setting
        update_data['website_url'] = contact_data.website_url
        update_data['phone'] = contact_data.phone
        update_data['email'] = contact_data.email
        update_data['primary_contact_info'] = contact_info_dict_to_serializable(contact_data.primary_contact_info)
        update_data['secondary_contact_info'] = contact_info_dict_to_serializable(contact_data.secondary_contact_info)

        # 4. Use PostgreSQL UPSERT (INSERT ... ON CONFLICT ... DO UPDATE)
        # This handles both creating new contact records and updating existing ones
        upsert_stmt = insert(OrganizationContact).values(
            org_id=org.id,
            **update_data
        )
        
        # On conflict (org_id already exists), update the fields
        upsert_stmt = upsert_stmt.on_conflict_do_update(
            index_elements=['org_id'],
            set_=update_data
        )
        
        await db.execute(upsert_stmt)
        await db.commit()

        # 5. Fetch the updated/created contact record to return in response
        updated_contact_query = select(OrganizationContact).where(OrganizationContact.org_id == org.id)
        updated_contact_result = await db.execute(updated_contact_query)
        updated_contact = updated_contact_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization contact information updated successfully",
            data={
                "org_id": org.id,
                "contact": {
                    "id": updated_contact.id,
                    "website_url": updated_contact.website_url,
                    "phone": updated_contact.phone,
                    "email": updated_contact.email,
                    "primary_contact_info": updated_contact.primary_contact_info,
                    "secondary_contact_info": updated_contact.secondary_contact_info
                }
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization contact: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization contact information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization contact: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating organization contact information",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateOrgContactForm(
        user_id=43,
        profile_id="example-org",
        active_org_id=1,
        website_url='https://predator.com',
        phone='+1-555-123-4567',
        email='contact@example-hospital.com',
        primary_contact_info={
            "name": "Dr. John Smith",
            "role": "Principal Investigator",
            "phone": "+1-555-123-4567",
            "email": "j.smith@example-hospital.com"
        },
        secondary_contact_info={
            "name": "Jane Doe",
            "role": "Research Coordinator",
            "phone": "+1-555-123-4568",
            "email": "j.doe@example-hospital.com"
        }
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)