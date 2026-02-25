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
from common.sqlalchemy_models.sites.site import KitsaSite, KitsaSiteContact, OrganizationSiteAssociation
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)

# Define update request model
class UpdateSiteContactForm(BaseModel):
    """Site contact update request model"""
    website_url             : Optional[str] = Field(None, max_length=512, description="Website URL")
    phone                   : Optional[str] = Field(None, max_length=50, description="Phone number")
    email                   : Optional[EmailStr] = Field(None, description="Email address")
    primary_contact_info    : Optional[Dict[str, ContactEntry]] = Field(None, description="Primary contact information: {\"0\": {\"name\", \"role\", \"email\", \"phone\"}, ...}")
    secondary_contact_info  : Optional[Dict[str, ContactEntry]] = Field(None, description="Secondary contact information: {\"0\": {\"name\", \"role\", \"email\", \"phone\"}, ...}")
    
    # System fields - will be set by the route handler
    user_id                 : Optional[int] = Field(None, description="User ID making the request - Added by system")
    profile_id              : Optional[int] = Field(None, description="Profile ID - Added by system")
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


async def handler(contact_data: UpdateSiteContactForm, db: DBSession):
    """
    Update/create contact information for a site.
    Organization admins/superadmins can update sites their org has access to.
    Kitsa admins/superadmins can update any site regardless of organization association.
    """
    try:
        user_id = contact_data.user_id
        active_org_id = contact_data.active_org_id
        profile_id = contact_data.profile_id

        # 1. Check if site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data=None
            )

        # 2. Check if user is a Kitsa admin/superadmin (they can update any site)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # If not Kitsa admin, check organization-site association and org permissions
            # Check if the organization has access to this profile
            org_site_query = select(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.org_id == active_org_id,
                    OrganizationSiteAssociation.site_id == site.id
                )
            )
            org_site_result = await db.execute(org_site_query)
            org_site_association = org_site_result.scalars().first()
            
            if not org_site_association:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Site profile with ID {profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update site contact information. Organization admin or superadmin role required.",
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
        upsert_stmt = insert(KitsaSiteContact).values(
            site_id=site.id,
            **update_data
        )

        # On conflict (site_id already exists), update the fields
        upsert_stmt = upsert_stmt.on_conflict_do_update(
            index_elements=['site_id'],
            set_=update_data
        )
        
        await db.execute(upsert_stmt)
        await db.commit()

        # 5. Fetch the updated/created contact record to return in response
        updated_contact_query = select(KitsaSiteContact).where(KitsaSiteContact.site_id == site.id)
        updated_contact_result = await db.execute(updated_contact_query)
        updated_contact = updated_contact_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site contact information updated successfully",
            data={
                "site_id": site.id,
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
        logger.error(f"Database error updating site contact: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating site contact information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating site contact: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating site contact information",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateSiteContactForm(
        user_id=33,
        profile_id="dana-farber-mas-boston-massachusetts-a724c1",
        active_org_id=1,
        website_url='https://example-hospital.com',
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