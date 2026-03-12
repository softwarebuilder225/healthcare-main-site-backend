import logging
from fastapi import HTTPException, status, UploadFile
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType, OrganizationContact
from common.sqlalchemy_models.user.user import User
from common.utils.util_user_permissions import check_kitsa_admin_superadmin
from common.utils.config_settings import get_settings
from common.media.uploader import MediaUploader, MediaUploadRequest
from common.media.s3_paths import get_s3_paths

# Set up logging
logger = logging.getLogger(__name__)

# Define update request model
class UpdateOrgForm(BaseModel):
    """Organization update request model"""
    name        : Optional[str] = Field(None, min_length=2, max_length=255, description="Organization name")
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
        settings = get_settings()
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
        
        # Check user permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update user profiles. Kitsa admin or higher role required."
            )
        
        # Separate organization fields from contact fields
        update_data = {
            field: getattr(org_data, field) 
            for field in ['name', 
                          'description', 
                          'logo_url', 
                          'address1', 
                          'address2', 
                          'city', 
                          'state', 
                          'postal_code', 
                          'country']
            if getattr(org_data, field) is not None
        }
        
        # Handle contact fields separately
        contact_update_data = {
            field: getattr(org_data, field)
            for field in ['website', 'phone', 'email']
            if getattr(org_data, field) is not None
        }
        
        # Map 'website' to 'website_url' for OrganizationContact
        if 'website' in contact_update_data:
            contact_update_data['website_url'] = contact_update_data.pop('website')

        # Process profile photo if provided
        if org_data.profile_photo is not None:
            try:
                # Use MediaUploader for single photo upload with variants
                uploader = MediaUploader()
                upload_request = MediaUploadRequest(
                    file=org_data.profile_photo,
                    media_type="image",
                    base_path=get_s3_paths("org_logo", org_uq_id=org.org_uq_id).base_path,
                    media_category="profile"
                )
                
                result = await uploader.upload_single(upload_request)
                
                # Merge photo URL updates into update_data
                update_data.update({
                    'profile_photo_original_url': result.variant_urls.get('original'),
                    'profile_photo_thumbnail_url': result.variant_urls.get('thumbnail'),
                    'profile_photo_medium_url': result.variant_urls.get('medium'),
                })
                
                logger.info(f"Uploaded org photo for {org.org_uq_id}: {result.variant_urls}")
                
                # Track new keys to exclude from cleanup
                new_photo_keys = list(result.results.keys())  # Get S3 keys from results
                new_photo_s3_keys = [result.results[key].s3_key for key in new_photo_keys]
                
            except Exception as photo_error:
                logger.error(f"Error processing org profile photo: {str(photo_error)}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Error processing profile photo: {str(photo_error)}"
                )
        
        # If there's nothing to update, return early
        if not update_data and not contact_update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes to update",
                data={
                    "id": org.id,
                    "name": org.name,
                    "org_type": org.org_type.value
                }
            )
        
        # Update organization main fields
        if update_data:
            update_stmt = update(Organization).where(Organization.org_uq_id == org_uq_id).values(**update_data)
            await db.execute(update_stmt)
        
        # Update or create organization contact
        if contact_update_data:
            # Check if contact record exists
            contact_query = select(OrganizationContact).where(OrganizationContact.org_id == org.id)
            contact_result = await db.execute(contact_query)
            contact = contact_result.scalars().first()
            
            if contact:
                # Update existing contact
                contact_stmt = update(OrganizationContact).where(
                    OrganizationContact.org_id == org.id
                ).values(**contact_update_data)
                await db.execute(contact_stmt)
            else:
                # Create new contact record
                new_contact = OrganizationContact(
                    org_id=org.id,
                    **contact_update_data
                )
                db.add(new_contact)
        
        await db.commit()
        
        # Clean up ALL old photos from S3 after successful commit
        # This is more robust than tracking individual URLs - it handles DB/S3 sync issues
        if org_data.profile_photo is not None:
            try:
                uploader = MediaUploader()
                # Clean up old org_logo directory, excluding newly uploaded files
                uploader.cleanup_old_media(
                    scan_prefix=get_s3_paths("org_logo", org_uq_id=org_uq_id).scan_prefix,
                    exclude_keys=new_photo_s3_keys
                )
                logger.info(f"Cleaned up old photos for org {org_uq_id}")
            except Exception as cleanup_error:
                # Log but don't fail the request if cleanup fails
                logger.warning(f"Failed to clean up old photos from S3: {str(cleanup_error)}")
        
        # Fetch updated organization with contact to return in response
        updated_org_query = select(Organization, OrganizationContact).outerjoin(
            OrganizationContact,
            Organization.id == OrganizationContact.org_id
        ).where(Organization.org_uq_id == org_uq_id)
        updated_org_result = await db.execute(updated_org_query)
        result_row = updated_org_result.first()
        
        if not result_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_uq_id} not found after update"
            )
        
        updated_org, updated_contact = result_row
        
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
                "website": updated_contact.website_url if updated_contact else None,
                "logo_url": (
                    settings.s3_key_to_datastore_url(updated_org.profile_photo_medium_url)
                    if updated_org.profile_photo_medium_url else updated_org.logo_url
                ),
                "address": {
                    "address1": updated_org.address1,
                    "address2": updated_org.address2,
                    "city": updated_org.city,
                    "state": updated_org.state,
                    "postal_code": updated_org.postal_code,
                    "country": updated_org.country
                },
                "contact": {
                    "phone": updated_contact.phone if updated_contact else None,
                    "email": updated_contact.email if updated_contact else None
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
    from common.utils.utils_test import test_handler, MockUploadFile
    
    # Create test mock photo
    mock_photo = MockUploadFile("updated-logo.jpg", size=(300, 300), color='green')

    request = UpdateOrgForm(
        user_id=5,
        org_uq_id='ko-ec2f7c05',
        name='Organization Name',
        description='Updated description of the organization',
        website='https://updated-example.org',
        logo_url='https://updated-example.org/logo.png',
        profile_photo=mock_photo,  # Include test photo
        address1='456 New Street',
        address2='Suite 200',
        city='San Francisco',
        state='CA',
        postal_code='94107',
        country='USA',
        phone='+19876543210',
        email='updated@example.org'
    )
    
    print("🧪 Testing Organization Update with Photo Upload")
    print("=" * 50)
    result = test_handler(handler, request, stage='dev')
    print(result)