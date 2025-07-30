import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select

from common.db.dependencies                                 import DBSession
from common.models.api_models                               import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site    import ClaimSiteRequest
from common.auth.email_service                              import EmailService

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AddClaimSiteForm(BaseModel):
    """Request model for creating a new claim site"""

    site_id                 : int = Field(..., description="Site ID to claim")
    name                    : str = Field(..., description="Name of the person claiming the site")
    contact_email           : str = Field(..., description="Contact email address")
    contact_phone           : Optional[str] = Field(None, description="Contact phone number")
    role                    : Optional[str] = Field(None, description="Role of the person claiming the site")
    comment                 : Optional[str] = Field(None, description="Comment about the claim")
    tags                    : Optional[List[str]] = Field(default_factory=list, description="Tags for the claim")
    notes                   : Optional[str] = Field(None, description="Additional notes")

    model_config = {
        "json_schema_extra": {
            "example": {
                "site_id": 123,
                "name": "Dr. John Smith",
                "contact_email": "john.smith@hospital.com",
                "contact_phone": "+1-555-123-4567",
                "role": "Principal Investigator",
                "comment": "I am the principal investigator at this site and would like to claim ownership.",
                "tags": ["urgent", "high-priority"],
                "notes": "Site has been operational for 2 years"
            }
        }
    }


class ClaimSiteResponse(BaseModel):
    """Response model for a claim site"""
    id                      : int
    site_id                 : int
    name                    : str
    contact_email           : str
    contact_phone           : Optional[str] = None
    role                    : Optional[str] = None
    comment                 : Optional[str] = None
    status                  : str
    tags                    : List[str]
    notes                   : Optional[str] = None
    created_at              : str
    updated_at              : str


async def handler(form: AddClaimSiteForm, db: DBSession, user_id: Optional[int] = None):
    try:
        # Check if a claim already exists for this site_id and contact_email
        existing_claim_query = select(ClaimSiteRequest).where(
            ClaimSiteRequest.site_id == form.site_id,
            ClaimSiteRequest.contact_email == form.contact_email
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
            tags                    = form.tags or [],
            notes                   = form.notes,
            created_by              = user_id,
            updated_by              = user_id
        )
        
        # Add to database
        db.add(new_claim_site)
        await db.commit()
        await db.refresh(new_claim_site)
        
        # Prepare response
        response = ClaimSiteResponse(
            id              = new_claim_site.id,
            site_id         = new_claim_site.site_id,
            name            = new_claim_site.name,
            contact_email   = new_claim_site.contact_email,
            contact_phone   = new_claim_site.contact_phone,
            role            = new_claim_site.role,
            comment         = new_claim_site.comment,
            status          = new_claim_site.status.value,
            tags            = new_claim_site.tags or [],
            notes           = new_claim_site.notes,
            created_at      = new_claim_site.created_at.isoformat(),
            updated_at      = new_claim_site.updated_at.isoformat()
        )
        
        # Send email to user
        email_service = EmailService()
        email_service.send_claim_site_email(
            email=new_claim_site.contact_email,
            claim_data={
                'name': new_claim_site.name,
                'contact_email': new_claim_site.contact_email,
                'contact_phone': new_claim_site.contact_phone,
                'role': new_claim_site.role,
                'comment': new_claim_site.comment,
                'status': new_claim_site.status.value,
                'site_id': new_claim_site.site_id
            }
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site request created successfully",
            data=response
        )
        
    except Exception as e:
        logger.error(f"Error creating claim site request: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to create claim site request",
            data=None
        )
