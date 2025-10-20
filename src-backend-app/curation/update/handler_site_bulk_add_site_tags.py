import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, update, func, text
from sqlalchemy.dialects.postgresql import array

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkAddSiteTagsForm(BaseModel):
    """Request model for bulk adding site tags to multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to add site tags to")
    site_tags: List[str] = Field(..., description="Site tags to add to all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "site_tags": ["academic", "hospital", "trauma_center"]
            }
        }
    }


class BulkSiteTagsResponse(BaseModel):
    """Response model for bulk site tag operations"""
    total_sites_requested: int = Field(..., description="Total number of sites requested")
    updated_sites: List[str] = Field(default_factory=list, description="Kitsa IDs that were updated")
    invalid_kitsa_ids: List[str] = Field(default_factory=list, description="Kitsa IDs that don't exist")
    site_tags_added: List[str] = Field(..., description="Site tags that were added")
    status: str = Field(..., description="Status of the bulk operation")
    message: str = Field(..., description="Detailed message about the operation")


async def handler(form: BulkAddSiteTagsForm, db: DBSession):
    """Add site tags to multiple sites at once. Tags are appended to existing site_tags."""
    try:
        kitsa_ids = form.kitsa_ids
        # Convert site_tags to lowercase for consistent storage
        site_tags_to_add = [tag.lower().strip() for tag in form.site_tags]

        if not site_tags_to_add:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No site tags provided to add",
                data=None
            )

        # Validate which Kitsa IDs exist
        sites_query = await db.execute(
            select(KitsaSite.kitsa_id)
            .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        )
        valid_kitsa_ids = [row.kitsa_id for row in sites_query.fetchall()]
        invalid_kitsa_ids = list(set(kitsa_ids) - set(valid_kitsa_ids))

        if not valid_kitsa_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided Kitsa IDs exist",
                data=None
            )

        # Update sites: add new site_tags to existing site_tags array without duplicates
        # Use PostgreSQL's array union operator to avoid duplicates
        for kitsa_id in valid_kitsa_ids:
            update_stmt = (
                update(KitsaSite)
                .where(KitsaSite.kitsa_id == kitsa_id)
                .values(
                    site_tags=text(
                        "ARRAY(SELECT DISTINCT UNNEST(site_tags || :new_tags))"
                    ).bindparams(new_tags=site_tags_to_add)
                )
            )
            await db.execute(update_stmt)
        await db.commit()

        # Build response message
        message_parts = []
        message_parts.append(f"Added site tags to {len(valid_kitsa_ids)} sites")
        if invalid_kitsa_ids:
            message_parts.append(f"Ignored {len(invalid_kitsa_ids)} invalid Kitsa IDs")

        message = ". ".join(message_parts) + "." if message_parts else "No changes made."

        return BulkSiteTagsResponse(
            total_sites_requested=len(kitsa_ids),
            updated_sites=valid_kitsa_ids,
            invalid_kitsa_ids=invalid_kitsa_ids,
            site_tags_added=site_tags_to_add,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk add site tags: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk add site tags: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkAddSiteTagsForm(
        kitsa_ids=["KS-E7673BF8", "KS-5C498CAE"],
        site_tags=["academicss", "hospital", "trauma_center"]
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
