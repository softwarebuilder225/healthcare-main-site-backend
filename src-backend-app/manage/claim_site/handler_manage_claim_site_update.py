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
    claim_site_id         : Optional[int] = Field(None, description="Claim site ID to update (set by the API)")
    status                : Optional[str] = Field(None, description="Status to update")
    tags                  : Optional[List[str]] = Field(None, description="Tags to update")
    notes                 : Optional[str] = Field(None, description="Notes to update")

    model_config = {
        "json_schema_extra": {
            "example": {
                "claim_site_id": 123,
                "status": "in_review",
                "tags": ["verified", "approved"],
                "notes": "Contact information verified and approved."
            }
        }
    }


class UpdateClaimSiteResponse(BaseModel):
    """Response model for updated claim site"""
    id: int
    site_id: int
    name: str
    contact_email: str
    contact_phone: Optional[str] = None
    role: Optional[str] = None
    comment: Optional[str] = None
    status: str
    tags: List[str]
    notes: Optional[str] = None
    created_at: str
    updated_at: str


async def handler(form: UpdateClaimSiteForm, db: DBSession):
    try:
        # Validate that claim_site_id is provided
        if not form.claim_site_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Claim site ID is required",
                data=None
            )
        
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
        if form.status is not None:
            try:
                update_data["status"] = RequestSiteStatus(form.status)
            except ValueError:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid status value: {form.status}. Valid values are: {[s.value for s in RequestSiteStatus]}",
                    data=None
                )
        if form.tags is not None:
            update_data["tags"] = form.tags
        if form.notes is not None:
            update_data["notes"] = form.notes
        
        # If no fields to update, return current data
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No changes to update",
                data=None
            )
        
        # Update the claim site
        update_query = update(ClaimSiteRequest).where(
            ClaimSiteRequest.id == form.claim_site_id
        ).values(**update_data)
        
        await db.execute(update_query)
        await db.commit()
        
        # Refresh the claim site to get updated data
        await db.refresh(claim_site)
        
        # Prepare response with updated data
        response = UpdateClaimSiteResponse(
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
            created_at=claim_site.created_at.isoformat(),
            updated_at=claim_site.updated_at.isoformat()
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Claim site updated successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error updating claim site: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update claim site",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = UpdateClaimSiteForm(
        claim_site_id=5,
        status="in_review",
        tags=["verified", "high-priority"],
        notes="Updated contact information and verified details."
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)
