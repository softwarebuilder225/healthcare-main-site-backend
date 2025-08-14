import logging
import uuid
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

# Define request model
class CreateOrgForm(BaseModel):
    """Organization creation request model"""

    user_id     : int = Field(..., description="User ID of the creator - Added by system, not from request")
    name        : str = Field(..., min_length=2, max_length=255, description="Organization name")
    org_type    : OrgType = Field(..., description="Organization type (e.g., RESEARCH, HOSPITAL, SMO)")
    org_uq_id   : Optional[str] = Field(None, description="Custom organization ID (UUID will be generated if not provided)")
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

    model_config = {
        "use_enum_values": False,
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "Demo Organization",
                "org_type": "RESEARCH",
                "org_uq_id": "demo-org-123",
                "description": "A demo research organization",
                "website": "https://demo.org",
                "logo_url": "https://demo.org/logo.png",
                "address1": "123 Main St",
                "address2": "Suite 100",
                "city": "San Francisco",
                "state": "CA",
                "postal_code": "94105",
                "country": "USA",
                "phone": "+1234567890",
                "email": "info@demo.org"
            }
        }
    }



async def handler(org_data: CreateOrgForm, db: DBSession):
    """
    Create a new organization and add current user as admin.
    Only Kitsa admins or superadmins can create organizations.
    Cannot create Kitsa organizations.
    """
    try:
        user_id         = org_data.user_id
        
        # First, check if user is a Kitsa admin or superadmin
        kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA.value)
        kitsa_result    = await db.execute(kitsa_org_query)
        kitsa_org       = kitsa_result.scalars().first()


        if not kitsa_org:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Kitsa organization not found in the system"
            )
        
        # Check if user is an admin in Kitsa organization
        admin_check_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN.value, OrganizationRoleType.SUPERADMIN.value])
            )
        )
        admin_check_result = await db.execute(admin_check_query)
        is_admin = admin_check_result.scalars().first()
        
        if not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create organizations. Kitsa admin or higher role required."
            )
        
        # Generate a unique ID for the organization
        if org_data.org_uq_id:
            org_uq_id = org_data.org_uq_id
            
            # Check if an organization with this ID already exists
            existing_org_query = select(Organization).where(Organization.org_uq_id == org_uq_id)
            existing_org_result = await db.execute(existing_org_query)
            existing_org = existing_org_result.scalars().first()
            
            if existing_org:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Organization with Unique ID '{org_uq_id}' already exists"
                )
        else:
            org_uq_id = str(uuid.uuid4())

        # Ensure org_type is properly converted to enum object
        if isinstance(org_data.org_type, str):
            try:
                org_type = OrgType(org_data.org_type)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid organization type: {org_data.org_type}"
                )
        else:
            org_type = org_data.org_type
        
        # Prevent creation of Kitsa organizations
        if org_type == OrgType.KITSA:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create Kitsa organization. Kitsa organizations are system-managed."
            )
        
        # Create new organization
        print("Creating new organization...")
        new_org = Organization(
            org_uq_id   =org_uq_id,
            org_type    =org_type,
            name        =org_data.name,
            description =org_data.description,
            website     =org_data.website,
            logo_url    =org_data.logo_url,
            address1    =org_data.address1,
            address2    =org_data.address2,
            city        =org_data.city,
            state       =org_data.state,
            postal_code =org_data.postal_code,
            country     =org_data.country,
            phone       =org_data.phone,
            email       =org_data.email
        )
        
        db.add(new_org)
        await db.commit()

        # Return the created organization
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization created successfully",
            data={
                "org_uq_id" : new_org.org_uq_id,
                "name"      : new_org.name,
                "org_type"  : new_org.org_type.value,
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error creating organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error creating organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating organization"
        )
    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    profile_data = CreateOrgForm(
        user_id=5,
        name="Demo Org",
        org_uq_id="demo-org-789",
        org_type= 'smo',
        description="A demo organization",
        website="https://demo.org",
        logo_url="https://demo.org/logo.png",
        address1="123 Main St",
        address2="Suite 100",
        city="San Francisco",
        state="CA",
        postal_code="94105",
        country="USA",
        phone="+1234567890",
        email="info@demo.org"
    )
    result = test_handler(handler, profile_data, stage='dev')
    print(result)