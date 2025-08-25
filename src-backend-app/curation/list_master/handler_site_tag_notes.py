import logging
from typing import List, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 

# Import the necessary models
from common.sqlalchemy_models.sites.curation import SiteCurationMaster

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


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
    kitsa_id: str
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    updates_applied: List[str] = Field(description="List of fields that were updated")


async def handler(request: SiteTagsNotesRequest, db: DBSession):
    """
    Update tags and/or notes for a site .
    
    """
    try:
        # Validate that at least one field is provided for update
        if not request.has_updates():
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="At least one field (tags or notes) must be provided for update",
                data=None
            )
        
        kitsa_id = request.kitsa_id
        
        # Fetch the site curation master record
        stmt = select(SiteCurationMaster).where(SiteCurationMaster.kitsa_id == kitsa_id)
        result = await db.execute(stmt)
        site = result.scalar_one_or_none()
        
        if not site:
            raise HTTPException(status_code=404, detail=f"Site not found with Kitsa ID: {kitsa_id}")
        
        # Track which fields are being updated
        updates_applied = []
        
        # Update tags if provided
        if request.tags is not None:
            site.tags = request.tags
            updates_applied.append("tags")
            logger.info(f"Updated tags for site {kitsa_id}: {request.tags}")
        
        # Update notes if provided
        if request.notes is not None:
            site.notes = request.notes
            updates_applied.append("notes")
            logger.info(f"Updated notes for site {kitsa_id}")
        
        # Commit all changes in a single transaction
        await db.commit()
        
        # Prepare response data
        response_data = SiteTagsNotesResponse(
            kitsa_id=kitsa_id,
            tags=site.tags,
            notes=site.notes,
            updates_applied=updates_applied
        )
        
        update_message = f"Successfully updated {', '.join(updates_applied)} for site {kitsa_id}"
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=update_message,
            data=response_data.model_dump()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating site {request.kitsa_id}: {str(e)}")
        await db.rollback()  
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to update site tags and/or notes",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test updating both tags and notes
    request_both = SiteTagsNotesRequest(
        kitsa_id="KS-129AA34F",
        tags=["cardiology", "research"],
        notes="Test note for combined update"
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
    
    print("Testing combined update...")
    result = test_handler(handler, request_notes_only, stage='dev')
    print(result)