import logging
import uuid
from fastapi import HTTPException, status, UploadFile
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType, OrganizationContact
from common.utils.util_user_permissions import check_kitsa_admin_superadmin
from common.utils.utils_photos import (
    validate_image_file, process_image, upload_photo_to_s3,
    delete_s3_objects, generate_random_key
)
from common.utils.config_settings import get_settings

# Set up logging
logger = logging.getLogger(__name__)


def generate_profile_id(org_name: str, org_type: str = None, city: str = None, state: str = None) -> str:
    """Generate a SEO-friendly profile ID from org name, city, and state"""
    # Clean and format the strings - only keep ASCII alphanumeric characters and spaces
    clean_name = ''.join(char.lower() for char in org_name if char.isascii() and (char.isalnum() or char.isspace()))
    clean_city = ''.join(char.lower() for char in (city or '') if char.isascii() and (char.isalnum() or char.isspace()))
    clean_state = ''.join(char.lower() for char in (state or '') if char.isascii() and (char.isalnum() or char.isspace()))
    
    # Replace spaces with hyphens and create profile ID
    profile_parts = []
    if clean_name.strip():
        profile_parts.append('-'.join(clean_name.strip().split()))
    if clean_city.strip():
        profile_parts.append('-'.join(clean_city.strip().split()))
    elif clean_state.strip():  # Use state if city is missing
        profile_parts.append('-'.join(clean_state.strip().split()))
    
    profile_id = '-'.join(profile_parts)
    
    # Add timestamp suffix to ensure uniqueness
    unique_part = uuid.uuid4().hex[:6]
    return f"{profile_id}-{unique_part}"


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
    profile_photo: Optional[UploadFile] = Field(None, description="Organization profile photo")
    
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
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to create organization. Kitsa admin or higher role required."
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
        
        # Generate profile_id
        profile_id = generate_profile_id(org_data.name, org_type.value, org_data.city, org_data.state)
        
        # Process profile photo if provided
        profile_photo_urls = {}
        if org_data.profile_photo:
            try:
                # Validate file
                validate_image_file(org_data.profile_photo)
                
                # Read file data
                file_data = await org_data.profile_photo.read()
                
                # Generate unique filename base
                random_key = generate_random_key()
                
                # Get settings
                settings = get_settings()
                
                # Process and upload images
                image_variants = [
                    ("original", settings.PROFILE_ORIGINAL_MAX_SIZE, 90),
                    ("thumbnail", settings.PROFILE_THUMBNAIL_SIZES["small"], 80),
                    ("medium", settings.PROFILE_THUMBNAIL_SIZES["medium"], 80)
                ]
                
                for variant_name, size, quality in image_variants:
                    # Process image
                    processed_data = process_image(file_data, size, quality=quality)
                    
                    # Generate S3 key and CloudFront path
                    cloudfront_path = f"public/org_logo/{org_uq_id}/{random_key}/logo_{variant_name}.webp"
                    s3_key = settings.get_public_s3_key(f"org_logo/{org_uq_id}/{random_key}/logo_{variant_name}.webp")

                    # Upload to S3
                    if not upload_photo_to_s3(processed_data, s3_key):
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Failed to upload {variant_name} image"
                        )
                    
                    # Store CloudFront path
                    profile_photo_urls[variant_name] = cloudfront_path
                    logger.info(f"Uploaded {variant_name} image for org {org_uq_id} with key: {cloudfront_path}")
                    
            except Exception as photo_error:
                logger.error(f"Error processing profile photo: {str(photo_error)}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Error processing profile photo: {str(photo_error)}"
                )
        
        # Create new organization
        print("Creating new organization...")
        new_org = Organization(
            org_uq_id   =org_uq_id,
            profile_id  =profile_id,
            org_type    =org_type,
            name        =org_data.name,
            description =org_data.description,
            logo_url    =org_data.logo_url,
            address1    =org_data.address1,
            address2    =org_data.address2,
            city        =org_data.city,
            state       =org_data.state,
            postal_code =org_data.postal_code,
            country     =org_data.country,
            # Add profile photo URLs if they exist
            profile_photo_original_url=profile_photo_urls.get("original"),
            profile_photo_thumbnail_url=profile_photo_urls.get("thumbnail"),
            profile_photo_medium_url=profile_photo_urls.get("medium")
        )
        
        db.add(new_org)
        await db.flush()  # Flush to get the org ID
        
        # Create organization contact if any contact info is provided
        if org_data.website or org_data.phone or org_data.email:
            org_contact = OrganizationContact(
                org_id=new_org.id,
                website_url=org_data.website,
                phone=org_data.phone,
                email=org_data.email
            )
            db.add(org_contact)
        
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