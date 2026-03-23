import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, join, func, desc, and_, or_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.utils.config_settings import get_settings
from common.utils.util_user_permissions import check_kitsa_admin_superadmin

# Import the necessary models
from common.sqlalchemy_models.user.org import Organization, OrganizationContact, OrganizationMedia

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# Get application settings
settings = get_settings()


class OrgDetailRequest(BaseModel):
    """Request model for retrieving an organization detail"""
    profile_id    : str = Field(..., description="The Profile ID of the organization to retrieve")
    user_id       : Optional[int] = Field(None, description="User ID of the caller - Added by system")
    active_org_id : Optional[int] = Field(None, description="Active org ID of the caller - Added by system")

    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "example-org-profile-id"
            }
        }
    }


class OrgMediaResponse(BaseModel):
    """Response model for organization media"""
    media_type: str
    title: Optional[str] = None
    description: Optional[str] = None
    url: str


class OrgContactResponse(BaseModel):
    """Response model for an organization contact"""
    website_url: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    primary_contact_info: Optional[Dict[str, Any]] = None
    secondary_contact_info: Optional[Dict[str, Any]] = None


class OrgDetailResponse(BaseModel):
    """Response model for the organization detail endpoint"""
    # Organization Details
    org_id: int
    profile_id: str
    org_uq_id: str
    org_type: str
    name: str
    description: Optional[str] = None
    logo_url: Optional[str] = None
    is_profile_visible: bool = True
    
    # Profile photos
    profile_photo_original_url: Optional[str] = None
    profile_photo_thumbnail_url: Optional[str] = None
    profile_photo_medium_url: Optional[str] = None
    
    # Location Information
    address1: Optional[str] = None
    address2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    
    # Contact Information
    contact: Optional[OrgContactResponse] = None
    
    # QR Code
    qr_code_url: Optional[str] = None
    
    # Related Information
    media: List[OrgMediaResponse] = []


async def handler(request: OrgDetailRequest, db: DBSession):
    try:
        # Single query to get organization with contact information
        main_query = (
            select(
                Organization,
                OrganizationContact
            )
            .outerjoin(OrganizationContact, Organization.id == OrganizationContact.org_id)
            .where(Organization.profile_id == request.profile_id)
        )
        
        main_result = await db.execute(main_query)
        main_data = main_result.first()
        
        if not main_data or not main_data[0]:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Organization with profile_id {request.profile_id} not found",
                data=None
            )

        org, contact = main_data

        # Enforce visibility: if profile is private, only org members and Kitsa admins may view it
        if not org.is_profile_visible:
            is_org_member = request.active_org_id == org.id
            if not is_org_member:
                is_kitsa_admin = (
                    request.user_id is not None and
                    await check_kitsa_admin_superadmin(request.user_id, db)
                )
                if not is_kitsa_admin:
                    return StandardResponse(
                        status=ResponseStatus.ERROR,
                        message=f"Organization with profile_id {request.profile_id} not found",
                        data=None
                    )
        
        # Initialize the response with basic organization details
        response = OrgDetailResponse(
            org_id=org.id,
            profile_id=org.profile_id,
            org_uq_id=org.org_uq_id,
            org_type=org.org_type.value,
            name=org.name,
            description=org.description,
            logo_url=org.logo_url,
            is_profile_visible=org.is_profile_visible,
            profile_photo_original_url=(
                settings.s3_key_to_datastore_url(org.profile_photo_original_url)
                if org.profile_photo_original_url else None
            ),
            profile_photo_thumbnail_url=(
                settings.s3_key_to_datastore_url(org.profile_photo_thumbnail_url)
                if org.profile_photo_thumbnail_url else None
            ),
            profile_photo_medium_url=(
                settings.s3_key_to_datastore_url(org.profile_photo_medium_url)
                if org.profile_photo_medium_url else None
            ),
            address1=org.address1,
            address2=org.address2,
            city=org.city,
            state=org.state,
            postal_code=org.postal_code,
            country=org.country,
            latitude=float(org.latitude) if org.latitude else None,
            longitude=float(org.longitude) if org.longitude else None,
            media=[]
        )
        
        # Add contact information if available
        if contact:
            response.contact = OrgContactResponse(
                website_url=contact.website_url,
                phone=contact.phone,
                email=contact.email,
                primary_contact_info=contact.primary_contact_info,
                secondary_contact_info=contact.secondary_contact_info
            )
        
        # Get media in a separate query
        media_query = select(OrganizationMedia).where(OrganizationMedia.org_id == org.id)
        media_result = await db.execute(media_query)
        media_items = media_result.scalars().all()
        
        # Process media
        for media in media_items:
            response.media.append(OrgMediaResponse(
                media_type=str(media.media_type),
                title=media.title,
                description=media.description,
                url=media.url
            ))
        
        # Get or generate QR code
        if org.qr_code_url:
            response.qr_code_url = org.qr_code_url
        else:
            # Generate new QR code
            from common.media.qrcode import generate_qr_code
            qr_code_url = await generate_qr_code(
                profile_type="org",
                profile_id=org.org_uq_id
            )
            response.qr_code_url = qr_code_url
            
            # Update organization with new QR code URL
            org.qr_code_url = qr_code_url
            await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization details retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error retrieving organization detail: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving organization detail: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = OrgDetailRequest(
        profile_id="f8bece33-7201-4d6b-a44b-820351b24425",
        # active_org_id=40,
        # user_id=73
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
