import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import ClaimSiteRequest, RequestSiteStatus

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class UpdateClaimSiteForm(BaseModel):
    """Request model for updating a claim site"""
    claim_site_id         : int = Field(..., description="Claim site ID to update")
    name                  : Optional[str] = Field(None, description="Name to update")
    contact_email         : Optional[str] = Field(None, description="Contact email to update")
    contact_phone         : Optional[str] = Field(None, description="Contact phone to update")
    role                  : Optional[str] = Field(None, description="Role to update")
    comment               : Optional[str] = Field(None, description="Comment to update")
    status                : Optional[str] = Field(None, description="Status to update")
    tags                  : Optional[List[str]] = Field(None, description="Tags to update")
    notes                 : Optional[str] = Field(None, description="Notes to update")

    model_config = {
        "json_schema_extra": {
            "example": {
                "claim_site_id": 123,
                "name": "Dr. Jane Smith",
                "contact_email": "jane.smith@hospital.com",
                "contact_phone": "+1-555-987-6543",
                "role": "Site Coordinator",
                "comment": "Updated contact information and role.",
                "status": "in_review",
                "tags": ["verified", "approved"],
                "notes": "Contact information verified and approved."
            }
        }
    }


class ClaimSiteUpdateResponse(BaseModel):
    """Response model for updated claim site"""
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


async def handler(form: UpdateClaimSiteForm, db: DBSession):
    try:
        # Find the claim site
        query = select(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        )
        
        result = await db.execute(query)
        claim_site = result.scalar_one_or_none()
        
        if not claim_site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Claim site not found",
                data=None
            )
        
        # Prepare update data (only include fields that are provided)
        update_data = {}
        if form.name is not None:
            update_data["name"] = form.name
        if form.contact_email is not None:
            update_data["contact_email"] = form.contact_email
        if form.contact_phone is not None:
            update_data["contact_phone"] = form.contact_phone
        if form.role is not None:
            update_data["role"] = form.role
        if form.comment is not None:
            update_data["comment"] = form.comment
        if form.status is not None:
            try:
                update_data["status"] = RequestSiteStatus(form.status)
            except ValueError:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Invalid status value",
                    data=None
                )
        if form.tags is not None:
            update_data["tags"] = form.tags
        if form.notes is not None:
            update_data["notes"] = form.notes
        
        # If no fields to update, return current data
        if not update_data:
            response = ClaimSiteUpdateResponse(
                id=claim_site.id,
                site_id=claim_site.site_id,
                name=claim_site.name,
                contact_email=claim_site.contact_email,
                contact_phone=claim_site.contact_phone,
                role=claim_site.role,
                comment=claim_site.comment,
                status=claim_site.status.value,
                tags=claim_site.tags or [],
                notes=claim_site.notes,
            )
            
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes to update",
                data=response
            )
        
        # Update the claim site
        update_query = update(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        ).values(**update_data)
        
        await db.execute(update_query)
        await db.commit()
        
        # Refresh the claim site to get updated data
        await db.refresh(claim_site)
        
        # Prepare response
        response = ClaimSiteUpdateResponse(
            id=claim_site.id,
            site_id=claim_site.site_id,
            name=claim_site.name,
            contact_email=claim_site.contact_email,
            contact_phone=claim_site.contact_phone,
            role=claim_site.role,
            comment=claim_site.comment,
            status=claim_site.status.value,
            tags=claim_site.tags or [],
            notes=claim_site.notes,
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site updated successfully",
            data=response
        )
        
    except Exception as e:
        logger.error(f"Error updating claim site: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update claim site",
            data=None
        )
