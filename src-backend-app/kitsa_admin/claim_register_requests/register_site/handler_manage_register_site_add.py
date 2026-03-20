import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, EmailStr

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus
from common.auth.email_service import EmailService

# Set up logging
logger = logging.getLogger(__name__)


class CreateSiteRegistrationForm(BaseModel):
    """Form for creating a new site registration request"""
    
    # User ID (set by the API)
    user_id: Optional[int] = Field(None, description="User ID (set by the API)")
    
    # Site Information
    site_name: str = Field(..., min_length=2, max_length=255, description="Name of the site/facility")
    site_address: str = Field(..., min_length=1, max_length=255, description="Primary address of the site")
    site_address2: Optional[str] = Field(None, max_length=255, description="Secondary address line")
    site_city: str = Field(..., min_length=2, max_length=255, description="City")
    site_state: str = Field(..., min_length=2, max_length=255, description="State/Province")
    site_zip_code: str = Field(..., min_length=3, max_length=255, description="ZIP/Postal code")
    site_country: str = Field(..., min_length=2, max_length=255, description="Country")
    
    # Optional coordinates
    site_latitude: float = Field(None, ge=-90, le=90, description="Latitude coordinate")
    site_longitude: float = Field(None, ge=-180, le=180, description="Longitude coordinate")
    
    # Contact Information
    contact_name: str = Field(..., min_length=2, max_length=255, description="Contact person name")
    contact_email: EmailStr = Field(..., description="Contact email address")
    contact_phone: Optional[str] = Field(None, max_length=255, description="Contact phone number")
    role: Optional[str] = Field(None, max_length=255, description="Contact person's role at the site")
    
    # Additional Information
    comment: Optional[str] = Field(None, max_length=500, description="Additional comments or notes")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "site_name": "Memorial Healthcare Research Center",
                "site_address": "123 Medical Drive",
                "site_address2": "Suite 200",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "site_zip_code": "02101",
                "site_country": "United States",
                "site_latitude": 42.3601,
                "site_longitude": -71.0589,
                "contact_name": "Dr. Jane Smith",
                "contact_email": "jane.smith@memorial.org",
                "contact_phone": "+1-617-555-0123",
                "role": "Research Director",
                "comment": "New research facility focusing on oncology clinical trials"
            }
        }
    }


async def handler(form: CreateSiteRegistrationForm, db: DBSession) -> StandardResponse:
    """
    Create a new site registration request.
    
    Args:
        form: The site registration form data (includes user_id)
        db: Database session
        
    Returns:
        StandardResponse with the created request details
    """
    try:
        logger.debug(f"Creating site registration request for site: {form.site_name}")
        
        # Check if a similar site registration already exists (case insensitive)
        existing_request_stmt = select(RegisterSiteRequest).where(
            func.lower(RegisterSiteRequest.site_name) == func.lower(form.site_name),
            func.lower(RegisterSiteRequest.site_city) == func.lower(form.site_city),
            func.lower(RegisterSiteRequest.site_state) == func.lower(form.site_state),
            func.lower(RegisterSiteRequest.contact_email) == func.lower(form.contact_email)
        )
        
        existing_request = await db.execute(existing_request_stmt)
        existing_request = existing_request.scalar_one_or_none()
        
        if existing_request:
            logger.warning(f"Duplicate site registration request attempted for {form.site_name} at {form.site_address}")
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="A similar site registration request already exists",
                data=None
            )
        
        # Create the new site registration request
        site_request = RegisterSiteRequest(
            site_name=form.site_name,
            site_address=form.site_address,
            site_address2=form.site_address2,
            site_city=form.site_city,
            site_state=form.site_state,
            site_zip_code=form.site_zip_code,
            site_country=form.site_country,
            site_latitude=form.site_latitude,
            site_longitude=form.site_longitude,
            contact_name=form.contact_name,
            contact_email=form.contact_email,
            contact_phone=form.contact_phone,
            role=form.role,
            comment=form.comment,
            status=RequestSiteStatus.NEW_REQUEST,
        )
        
        # Add to session and commit
        db.add(site_request)
        await db.commit()
        
        logger.info(f"Site registration request created successfully: ID {site_request.id} for {form.site_name}")
        
        # Send confirmation email to registrant (BCC sites@kitsa.com) + internal notification
        try:
            email_service = EmailService()
            registration_data = {
                'contact_name': site_request.contact_name,
                'site_name': site_request.site_name,
                'site_address': site_request.site_address,
                'site_address2': site_request.site_address2,
                'site_city': site_request.site_city,
                'site_state': site_request.site_state,
                'site_zip_code': site_request.site_zip_code,
                'site_country': site_request.site_country,
                'contact_email': site_request.contact_email,
                'contact_phone': site_request.contact_phone,
                'role': site_request.role,
                'comment': site_request.comment,
                'status': site_request.status.value,
                'reference_number': f"SR-{site_request.id:06d}"
            }
            # Confirmation to registrant (BCC already sends copy to sites@kitsa.com)
            email_service.send_register_site_email(
                email=site_request.contact_email,
                registration_data=registration_data
            )
            # Explicit internal notification to sites@kitsa.com
            email_service.send_register_site_notification_email(registration_data=registration_data)
        except Exception as e:
            logger.error(f"Failed to send registration confirmation email: {str(e)}")
            # Don't fail the entire request if email fails
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request submitted successfully",
            data={
                "id": site_request.id,
                "site_name": site_request.site_name,
                "site_address": site_request.site_address,
                "site_city": site_request.site_city,
                "site_state": site_request.site_state,
                "site_country": site_request.site_country,
                "contact_name": site_request.contact_name,
                "contact_email": site_request.contact_email,
                "status": site_request.status.value,
                "created_at": str(site_request.created_at) if hasattr(site_request, 'created_at') else None,
                "reference_number": f"SR-{site_request.id:06d}"  # Generate a human-readable reference number
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"The site name and contact email you entered already exists: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="The site name and contact email you entered already exists",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating site registration request: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred while creating site registration request",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = CreateSiteRegistrationForm(
        site_name="Memorial Healthcare Research Centers",
        site_address="123 Medical Drive",
        site_address2="Suite 200",
        site_city="Boston",
        site_state="Massachusetts",
        site_zip_code="02101",
        site_country="United States",
        site_latitude=42.3601,
        site_longitude=-71.0589,
        contact_name="Dr. Jane Smith",
        contact_email="notify@kitsa.ai",
        contact_phone="+1-617-555-0123",
        role="Research Director",
        comment="New research facility focusing on oncology clinical trials",
        user_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)
