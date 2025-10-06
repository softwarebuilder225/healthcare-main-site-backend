import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, update, text
from sqlalchemy.dialects.postgresql import array

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import SiteCurationMaster

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkAddTagsForm(BaseModel):
    """Request model for bulk adding tags to multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to add tags to")
    tags: List[str] = Field(..., description="Tags to add to all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "tags": ["cardiology", "research", "phase3"]
            }
        }
    }


class BulkTagsResponse(BaseModel):
    """Response model for bulk tag operations"""
    total_sites_requested: int = Field(..., description="Total number of sites requested")
    updated_sites: List[str] = Field(default_factory=list, description="Kitsa IDs that were updated")
    invalid_kitsa_ids: List[str] = Field(default_factory=list, description="Kitsa IDs that don't exist")
    tags_added: List[str] = Field(..., description="Tags that were added")
    status: str = Field(..., description="Status of the bulk operation")
    message: str = Field(..., description="Detailed message about the operation")


async def handler(form: BulkAddTagsForm, db: DBSession):
    """Add tags to multiple sites at once. Tags are appended to existing tags without duplicates."""
    try:
        kitsa_ids = form.kitsa_ids
        tags_to_add = form.tags

        if not tags_to_add:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No tags provided to add",
                data=None
            )

        # Validate which Kitsa IDs exist
        sites_query = await db.execute(
            select(SiteCurationMaster.kitsa_id)
            .where(SiteCurationMaster.kitsa_id.in_(kitsa_ids))
        )
        valid_kitsa_ids = [row.kitsa_id for row in sites_query.fetchall()]
        invalid_kitsa_ids = list(set(kitsa_ids) - set(valid_kitsa_ids))

        if not valid_kitsa_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided Kitsa IDs exist",
                data=None
            )

        # Update curation entries: add new tags to existing tags array without duplicates
        # Use PostgreSQL's array operations to avoid duplicates
        for kitsa_id in valid_kitsa_ids:
            update_stmt = (
                update(SiteCurationMaster)
                .where(SiteCurationMaster.kitsa_id == kitsa_id)
                .values(
                    tags=text(
                        "ARRAY(SELECT DISTINCT UNNEST(tags || :new_tags))"
                    ).bindparams(new_tags=tags_to_add)
                )
            )
            await db.execute(update_stmt)
        
        await db.commit()

        # Build response message
        message_parts = []
        message_parts.append(f"Added tags to {len(valid_kitsa_ids)} curation entries")
        if invalid_kitsa_ids:
            message_parts.append(f"Ignored {len(invalid_kitsa_ids)} invalid Kitsa IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return BulkTagsResponse(
            total_sites_requested=len(kitsa_ids),
            updated_sites=valid_kitsa_ids,
            invalid_kitsa_ids=invalid_kitsa_ids,
            tags_added=tags_to_add,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk add tags: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk add tags: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkAddTagsForm(
        kitsa_ids=["KS-330BF644", "KS-CA6FB377", "KS-23699418"],
        tags=["cardiology", "oncology", "research"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
