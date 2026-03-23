import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ErrorResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite

logger = logging.getLogger(__name__)


class AffiliatedGroupsUpdateRequest(BaseModel):
    """Request model for updating affiliated groups"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site to update")
    affiliated_groups: List[str] = Field(..., description="The affiliated groups to set for the site")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "affiliated_groups": ["Group A", "Group B", "Group C"]
            }
        }
    }


async def handler(request: AffiliatedGroupsUpdateRequest, db: DBSession) -> StandardResponse:
    """Update affiliated_groups for a KitsaSite record"""
    try:
        affiliated_groups_lower = [g.lower().strip() for g in request.affiliated_groups]

        result = await db.execute(
            update(KitsaSite)
            .where(KitsaSite.kitsa_id == request.kitsa_id)
            .values(affiliated_groups=affiliated_groups_lower)
        )

        if result.rowcount == 0:
            return ErrorResponse(
                message=f"Site not found with Kitsa ID: {request.kitsa_id}"
            )

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully updated affiliated_groups for site {request.kitsa_id}",
            data={
                "kitsa_id": request.kitsa_id,
                "affiliated_groups": affiliated_groups_lower
            }
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating site {request.kitsa_id}: {str(e)}")
        return ErrorResponse(
            message=f"Failed to update affiliated groups: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = AffiliatedGroupsUpdateRequest(
        kitsa_id="ks-9be2334f",
        affiliated_groups=["TEST", "TEST2"]
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
