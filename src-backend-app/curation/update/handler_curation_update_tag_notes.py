import logging
from typing import List, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 
from common.sqlalchemy_models.sites.curation import SiteCurationMaster

logger = logging.getLogger(__name__)


class SiteTagsNotesRequest(BaseModel):
    """Request model for updating site tags and/or notes"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site to update")
    tags: Optional[List[str]] = Field(None, description="The tags to update (optional)")
    notes: Optional[str] = Field(None, description="The notes to update (optional)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "tags": ["cardiology", "oncology", "research"],
                "notes": "Updated site information based on latest verification"
            }
        }
    }

    def has_updates(self) -> bool:
        """Check if there are any updates to apply"""
        return self.tags is not None or self.notes is not None


class SiteTagsNotesResponse(BaseModel):
    """Response model for site tags and notes update"""
    kitsa_id: str = Field(..., description="Kitsa ID of the updated site")
    tags: Optional[List[str]] = Field(None, description="Current tags")
    notes: Optional[str] = Field(None, description="Current notes")
    updated_fields: List[str] = Field(default_factory=list, description="List of fields that were updated")


async def handler(request: SiteTagsNotesRequest, db: DBSession) -> StandardResponse:
    """Update tags and/or notes for a site curation master record"""
    try:
        # Validate that at least one field is provided for update
        if not request.has_updates():
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="At least one field (tags or notes) must be provided for update",
                data=None
            )
        
        # Build update dictionary with only provided fields
        update_data = {}
        updated_fields = []
        
        if request.tags is not None:
            update_data['tags'] = request.tags
            updated_fields.append("tags")
        
        if request.notes is not None:
            update_data['notes'] = request.notes
            updated_fields.append("notes")
        
        # Perform the update
        result = await db.execute(
            update(SiteCurationMaster)
            .where(SiteCurationMaster.kitsa_id == request.kitsa_id)
            .values(**update_data)
        )
        
        # Check if any rows were affected (site exists)
        if result.rowcount == 0:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site not found with Kitsa ID: {request.kitsa_id}",
                data=None
            )
        
        await db.commit()
        
        message = f"Successfully updated {' and '.join(updated_fields)} for site {request.kitsa_id}"
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=SiteTagsNotesResponse(
                kitsa_id=request.kitsa_id,
                tags=request.tags,
                notes=request.notes,
                updated_fields=updated_fields
            ).model_dump()
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site {request.kitsa_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to update site tags and/or notes: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test updating both tags and notes
    request = SiteTagsNotesRequest(
        kitsa_id="KS-991D687B",
        tags=[],
        notes=""
    )
    
    # Test updating only tags
    request_tags_only = SiteTagsNotesRequest(
        kitsa_id="KS-129AA34F",
        tags=["oncology", "clinical_trial"]
    )
    
    # Test updating only notes  
    request_notes_only = SiteTagsNotesRequest(
        kitsa_id="KS-129AA34F",
        notes="Updated notes only"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)