import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import SiteCurationTeamMember, SiteCurationTeamRole

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkRemoveTeamMembersForm(BaseModel):
    """Request model for bulk removing team members from multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to remove team members from")
    user_ids: List[int] = Field(..., description="User IDs to remove as team members")
    role: SiteCurationTeamRole = Field(..., description="Role of the team members to remove")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "user_ids": [1, 2, 3],
                "role": "CURATION_TEAM_MEMBER"
            }
        }
    }


class BulkRemoveTeamMembersResponse(BaseModel):
    """Response model for bulk team member removal operations"""
    role: str = Field(..., description="Role of team members removed")
    status: str = Field(..., description="Status of the bulk operation")
    message: str = Field(..., description="Detailed message about the operation")


async def handler(form: BulkRemoveTeamMembersForm, db: DBSession):
    """Remove team members from multiple sites at once. Only removes specified associations."""
    try:
        kitsa_ids = form.kitsa_ids
        user_ids = form.user_ids
        role = form.role

        if not user_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No user IDs provided to remove",
                data=None
            )

        # Delete the associations directly - database handles non-existent records
        delete_stmt = delete(SiteCurationTeamMember).where(
            and_(
                SiteCurationTeamMember.kitsa_id.in_(kitsa_ids),
                SiteCurationTeamMember.user_id.in_(user_ids),
                SiteCurationTeamMember.role == role
            )
        )
        await db.execute(delete_stmt)
        await db.commit()

        message = f"Successfully removed team members with role {role.value}"

        return BulkRemoveTeamMembersResponse(
            role=role.value,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk remove team members: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk remove team members: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkRemoveTeamMembersForm(
        kitsa_ids=["KS-129AA34F", "KS-991D687B"],
        user_ids=[1, 2],
        role="KITSA_SITE_OWNER"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
