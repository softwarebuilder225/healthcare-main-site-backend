import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, update, func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ErrorResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkRemoveAffiliatedGroupsForm(BaseModel):
    """Request model for bulk removing affiliated groups from multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to remove affiliated groups from")
    affiliated_groups: List[str] = Field(..., description="Affiliated groups to remove from all specified sites")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "affiliated_groups": ["Group A", "Group B"]
            }
        }
    }


async def handler(form: BulkRemoveAffiliatedGroupsForm, db: DBSession):
    """Remove affiliated_groups from multiple sites at once. Only removes specified groups, leaves others intact."""
    try:
        kitsa_ids = form.kitsa_ids
        groups_to_remove = [g.lower().strip() for g in form.affiliated_groups]

        if not groups_to_remove:
            return ErrorResponse(
                message="No affiliated groups provided to remove"
            )

        # Validate which Kitsa IDs exist
        sites_query = await db.execute(
            select(KitsaSite.kitsa_id)
            .where(KitsaSite.kitsa_id.in_(kitsa_ids))
        )
        valid_kitsa_ids = [row.kitsa_id for row in sites_query.fetchall()]
        invalid_kitsa_ids = list(set(kitsa_ids) - set(valid_kitsa_ids))

        if not valid_kitsa_ids:
            return ErrorResponse(
                message="None of the provided Kitsa IDs exist"
            )

        # Remove each group using array_remove
        for group in groups_to_remove:
            update_stmt = (
                update(KitsaSite)
                .where(KitsaSite.kitsa_id.in_(valid_kitsa_ids))
                .values(
                    affiliated_groups=func.array_remove(KitsaSite.affiliated_groups, group)
                )
            )
            await db.execute(update_stmt)

        await db.commit()

        message_parts = [f"Removed affiliated groups from {len(valid_kitsa_ids)} sites"]
        if invalid_kitsa_ids:
            message_parts.append(f"Ignored {len(invalid_kitsa_ids)} invalid Kitsa IDs")
        message = ". ".join(message_parts) + "."

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data={
                "total_sites_requested": len(kitsa_ids),
                "updated_sites": valid_kitsa_ids,
                "invalid_kitsa_ids": invalid_kitsa_ids,
                "affiliated_groups_removed": groups_to_remove,
            }
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk remove affiliated groups: {str(e)}")
        return ErrorResponse(
            message=f"Error in bulk remove affiliated groups: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = BulkRemoveAffiliatedGroupsForm(
        kitsa_ids=["ks-c0d281fb", "ks-48aa219e", "ks-bfa0d632"],
        affiliated_groups=["Group A"]
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
