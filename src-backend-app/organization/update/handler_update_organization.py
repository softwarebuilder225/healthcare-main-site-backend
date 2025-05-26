import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

# Define update request model
class UpdateOrgForm(BaseModel):
    """Organization update request model"""
    name        : Optional[str] = Field(None, min_length=2, max_length=255, description="Organization name")
    description : Optional[str] = Field(None, description="Organization description")
    website     : Optional[str] = Field(None, description="Organization website URL")
    logo_url    : Optional[str] = Field(None, description="URL to organization logo")

    # Address fields
    address1    : Optional[str] = Field(None, description="Address line 1")
    address2    : Optional[str] = Field(None, description="Address line 2")
    city        : Optional[str] = Field(None, description="City")
    state       : Optional[str] = Field(None, description="State/Province")
    postal_code : Optional[str] = Field(None, description="Postal/ZIP code")
    country     : Optional[str] = Field(None, description="Country")
    phone       : Optional[str] = Field(None, description="Contact phone number")
    email       : Optional[str] = Field(None, description="Contact email address")
    
    user_id     : int = Field(..., description="User ID making the request - Added by system")
    org_uq_id   : str = Field(None, description="Organization ID to update")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "Updated Organization Name",
                "description": "Updated description of the organization",
                "website": "https://updated-example.org",
                "logo_url": "https://updated-example.org/logo.png",
                "address1": "456 New Street",
                "address2": "Suite 200",
                "city": "San Francisco",
                "state": "CA",
                "postal_code": "94107",
                "country": "USA",
                "phone": "+19876543210",
                "email": "updated@example.org"
            }
        }
    }


async def handler(org_data: UpdateOrgForm, db: DBSession):
    """
    Update an organization's information.
    Only organization admins, Kitsa admins, or Kitsa superadmins can update an organization.
    """
    try:
        user_id     = org_data.user_id
        org_uq_id   = org_data.org_uq_id

        # Check if organization exists
        org_query = select(Organization).where(Organization.org_uq_id == org_uq_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_uq_id} not found"
            )
        
        # Check user permissions - three cases:
        # 1. User is a Kitsa admin/superadmin
        # 2. User is an admin of the organization being updated
        # 3. User doesn't have permissions
        
        has_permission = False
        
        # Case 1: Check if user is a Kitsa admin/superadmin
        kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
        kitsa_result = await db.execute(kitsa_org_query)
        kitsa_org = kitsa_result.scalars().first()
        
        if kitsa_org:
            kitsa_admin_query = select(OrganizationMember).where(
                and_(
                    OrganizationMember.org_id == kitsa_org.id,
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
                )
            )
            kitsa_admin_result = await db.execute(kitsa_admin_query)
            is_kitsa_admin = kitsa_admin_result.scalars().first()
            
            if is_kitsa_admin:
                has_permission = True
        
        # Case 2: Check if user is an admin of the organization being updated
        if not has_permission:
            org_admin_query = select(OrganizationMember).where(
                and_(
                    OrganizationMember.org_id == org.id,
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.role == OrganizationRoleType.ADMIN
                )
            )
            org_admin_result = await db.execute(org_admin_query)
            is_org_admin = org_admin_result.scalars().first()
            
            if is_org_admin:
                has_permission = True
        
        # Case 3: User doesn't have permissions
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update this organization. Organization admin or Kitsa admin/superadmin role required."
            )
        
        update_data = {
            field: getattr(org_data, field) 
            for field in ['name', 
                          'description', 
                          'website', 
                          'logo_url', 
                          'address1', 
                          'address2', 
                          'city', 
                          'state', 
                          'postal_code', 
                          'country', 
                          'phone', 
                          'email']
            if getattr(org_data, field) is not None
        }
        
        # If there's nothing to update, return early
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes to update",
                data={
                    "id": org.id,
                    "name": org.name,
                    "org_type": org.org_type.value
                }
            )
        
        # Update organization
        update_stmt = update(Organization).where(Organization.org_uq_id == org_uq_id).values(**update_data)
        await db.execute(update_stmt)
        await db.commit()
        
        # Fetch updated organization to return in response
        updated_org_query = select(Organization).where(Organization.org_uq_id == org_uq_id)
        updated_org_result = await db.execute(updated_org_query)
        updated_org = updated_org_result.scalars().first()
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization updated successfully",
            data={
                "id": updated_org.id,
                "org_uq_id": updated_org.org_uq_id,
                "name": updated_org.name,
                "org_type": updated_org.org_type.value,
                "description": updated_org.description,
                "website": updated_org.website,
                "logo_url": updated_org.logo_url,
                "address": {
                    "address1": updated_org.address1,
                    "address2": updated_org.address2,
                    "city": updated_org.city,
                    "state": updated_org.state,
                    "postal_code": updated_org.postal_code,
                    "country": updated_org.country
                },
                "contact": {
                    "phone": updated_org.phone,
                    "email": updated_org.email
                }
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error updating organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating organization"
        )
    

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateOrgForm(
        user_id=5,
        org_uq_id='demo-org-245',
        name='Updated Organization Name',
        description='Updated description of the organization',
        website='https://updated-example.org',
        logo_url='https://updated-example.org/logo.png',
        address1='456 New Street',
        address2='Suite 200',
        city='San Francisco',
        state='CA',
        postal_code='94107',
        country='USA',
        phone='+19876543210',
        email='updated@example.org'
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)