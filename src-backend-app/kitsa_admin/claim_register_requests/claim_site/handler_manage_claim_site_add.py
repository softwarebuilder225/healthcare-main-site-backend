import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, func

from common.db.dependencies                                 import DBSession
from common.models.api_models                               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site    import ClaimSiteRequest
from common.auth.email_service                              import EmailService

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AddClaimSiteForm(BaseModel):
    """Request model for creating a new claim site"""
    
    user_id                 : Optional[int] = Field(None, description="User ID (set by the API)")
    site_id                 : int = Field(..., description="Site ID to claim")
    name                    : str = Field(..., description="Name of the person claiming the site")
    contact_email           : str = Field(..., description="Contact email address")
    contact_phone           : Optional[str] = Field(None, description="Contact phone number")
    role                    : Optional[str] = Field(None, description="Role of the person claiming the site")
    comment                 : Optional[str] = Field(None, description="Comment about the claim")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 123,
                "name": "Dr. John Smith",
                "contact_email": "john.smith@hospital.com",
                "contact_phone": "+1-555-123-4567",
                "role": "Principal Investigator",
                "comment": "I am the principal investigator at this site and would like to claim ownership.",
            }
        }
    }


class ClaimSiteResponse(BaseModel):
    """Response model for a claim site"""
    name                    : str
    contact_email           : str
    contact_phone           : Optional[str] = None
    role                    : Optional[str] = None
    comment                 : Optional[str] = None
    status                  : str


async def handler(form: AddClaimSiteForm, db: DBSession):
    try:
        # Check if a claim already exists for this site_id and contact_email (case insensitive)
        existing_claim_query = select(ClaimSiteRequest).where(
            ClaimSiteRequest.site_id == form.site_id,
            func.lower(ClaimSiteRequest.contact_email) == func.lower(form.contact_email)
        )
        existing_claim_result = await db.execute(existing_claim_query)
        existing_claim = existing_claim_result.scalar_one_or_none()
        
        if existing_claim:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You already submitted site claim",
                data=None
            )
        
        # Create the claim site
        new_claim_site = ClaimSiteRequest(
            site_id                 = form.site_id,
            name                    = form.name,
            contact_email           = form.contact_email,
            contact_phone           = form.contact_phone,
            role                    = form.role,
            comment                 = form.comment,
        )
        
        # Add to database
        db.add(new_claim_site)
        await db.commit()
        
        # Prepare response
        response = ClaimSiteResponse(
            name            = new_claim_site.name,
            contact_email   = new_claim_site.contact_email,
            contact_phone   = new_claim_site.contact_phone,
            role            = new_claim_site.role,
            comment         = new_claim_site.comment,
            status          = new_claim_site.status.value,
        )
        
        # Send confirmation email to claimant + BCC sites@kitsa.com
        email_service = EmailService()
        claim_data = {
            'name': new_claim_site.name,
            'site_id': new_claim_site.site_id,
            'contact_email': new_claim_site.contact_email,
            'contact_phone': new_claim_site.contact_phone,
            'role': new_claim_site.role,
            'comment': new_claim_site.comment,
            'status': new_claim_site.status.value,
        }
        email_service.send_claim_site_email(
            email=new_claim_site.contact_email,
            claim_data=claim_data
        )
        # Send internal notification to sites@kitsa.com
        try:
            email_service.send_claim_site_notification_email(claim_data=claim_data)
        except Exception as e:
            logger.error(f"Failed to send internal claim notification: {str(e)}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site request created successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error creating claim site request: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to create claim site request",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = AddClaimSiteForm(
        site_id=110,
        name="Dr. John Smith",
        contact_email="notify@kitsa.ai",
        contact_phone="+1-555-123-4567",
        role="Principal Investigator",
        comment="I am the principal investigator at this site and would like to claim ownership.",
        user_id=1
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)