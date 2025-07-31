import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.manage.claim_register_site import RegisterSiteRequest, RequestSiteStatus

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class UpdateRegisterSiteForm(BaseModel):
    """Request model for updating a site registration request"""
    request_id            : Optional[int] = Field(None, description="Site registration request ID to update (set by the API)")
    status                : Optional[str] = Field(None, description="Status to update")
    tags                  : Optional[List[str]] = Field(None, description="Tags to update")
    notes                 : Optional[str] = Field(None, description="Notes to update")

    model_config = {
        "json_schema_extra": {
            "example": {
                "request_id": 123,
                "status": "in_review",
                "tags": ["verified", "priority"],
                "notes": "Site information verified and ready for approval."
            }
        }
    }


class UpdateRegisterSiteResponse(BaseModel):
    """Response model for updated site registration request"""
    id: int
    site_name: str
    site_address: str
    site_address2: Optional[str] = None
    site_city: str
    site_state: str
    site_zip_code: str
    site_country: str
    site_latitude: Optional[float] = None
    site_longitude: Optional[float] = None
    contact_name: str
    contact_email: str
    contact_phone: Optional[str] = None
    role: Optional[str] = None
    comment: Optional[str] = None
    status: str
    tags: List[str]
    notes: Optional[str] = None
    created_at: str
    updated_at: str


async def handler(form: UpdateRegisterSiteForm, db: DBSession):
    try:
        # Validate that request_id is provided
        if not form.request_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Site registration request ID is required",
                data=None
            )
        
        # Find the site registration request
        query = select(RegisterSiteRequest).where(
            RegisterSiteRequest.id == form.request_id
        )
        
        result = await db.execute(query)
        register_site = result.scalar_one_or_none()
        
        if not register_site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Site registration request not found",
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
        
        # Update the site registration request
        update_query = update(RegisterSiteRequest).where(
            RegisterSiteRequest.id == form.request_id
        ).values(**update_data)
        
        await db.execute(update_query)
        await db.commit()
        
        # Refresh the site registration request to get updated data
        await db.refresh(register_site)
        
        # Prepare response with updated data
        response = UpdateRegisterSiteResponse(
            id=register_site.id,
            site_name=register_site.site_name,
            site_address=register_site.site_address,
            site_address2=register_site.site_address2,
            site_city=register_site.site_city,
            site_state=register_site.site_state,
            site_zip_code=register_site.site_zip_code,
            site_country=register_site.site_country,
            site_latitude=float(register_site.site_latitude) if register_site.site_latitude else None,
            site_longitude=float(register_site.site_longitude) if register_site.site_longitude else None,
            contact_name=register_site.contact_name,
            contact_email=register_site.contact_email,
            contact_phone=register_site.contact_phone,
            role=register_site.role,
            comment=register_site.comment,
            status=register_site.status.value,
            tags=register_site.tags or [],
            notes=register_site.notes,
            created_at=register_site.created_at.isoformat(),
            updated_at=register_site.updated_at.isoformat()
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site registration request updated successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error updating site registration request: {str(e)}")
        await db.rollback()
        
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update site registration request",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    form = UpdateRegisterSiteForm(
        request_id=1,
        status="in_review",
        tags=["verified", "high-priority"],
        notes="Site information verified and contact details confirmed."
    )
    
    result = test_handler(handler, form, stage='dev')
    print(result)