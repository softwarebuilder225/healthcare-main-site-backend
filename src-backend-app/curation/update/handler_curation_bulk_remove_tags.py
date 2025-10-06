import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, update, func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import SiteCurationMaster

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkRemoveTagsForm(BaseModel):
    """Request model for bulk removing tags from multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to remove tags from")
    tags: List[str] = Field(..., description="Tags to remove from all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "tags": ["cardiology", "research"]
            }
        }
    }


class BulkRemoveTagsResponse(BaseModel):
    """Response model for bulk tag removal operations"""
    total_sites_requested: int = Field(..., description="Total number of sites requested")
    updated_sites: List[str] = Field(default_factory=list, description="Kitsa IDs that were updated")
    invalid_kitsa_ids: List[str] = Field(default_factory=list, description="Kitsa IDs that don't exist")
    tags_removed: List[str] = Field(..., description="Tags that were removed")
    status: str = Field(..., description="Status of the bulk operation")
    message: str = Field(..., description="Detailed message about the operation")


async def handler(form: BulkRemoveTagsForm, db: DBSession):
    """Remove tags from multiple sites at once. Only removes specified tags, leaves others intact."""
    try:
        kitsa_ids = form.kitsa_ids
        tags_to_remove = form.tags

        if not tags_to_remove:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No tags provided to remove",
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

        # Update sites: remove specified tags from existing tags array
        # Using array_remove to remove each tag
        # We need to apply array_remove for each tag to remove
        for tag in tags_to_remove:
            update_stmt = (
                update(SiteCurationMaster)
                .where(SiteCurationMaster.kitsa_id.in_(valid_kitsa_ids))
                .values(
                    tags=func.array_remove(SiteCurationMaster.tags, tag)
                )
            )
            await db.execute(update_stmt)
        
        await db.commit()

        # Build response message
        message_parts = []
        message_parts.append(f"Removed tags from {len(valid_kitsa_ids)} sites")
        if invalid_kitsa_ids:
            message_parts.append(f"Ignored {len(invalid_kitsa_ids)} invalid Kitsa IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return BulkRemoveTagsResponse(
            total_sites_requested=len(kitsa_ids),
            updated_sites=valid_kitsa_ids,
            invalid_kitsa_ids=invalid_kitsa_ids,
            tags_removed=tags_to_remove,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk remove tags: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk remove tags: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkRemoveTagsForm(
        kitsa_ids=["KS-330BF644", "KS-CA6FB377", "KS-186733BF"],
        tags=["cardiology", "research"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
