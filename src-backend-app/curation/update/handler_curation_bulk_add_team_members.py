import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.curation import SiteCurationTeamMember, SiteCurationTeamRole, SiteCurationMaster
from common.sqlalchemy_models.user.user import User

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class BulkAddTeamMembersForm(BaseModel):
    """Request model for bulk adding team members to multiple sites"""
    kitsa_ids: List[str] = Field(..., description="List of Kitsa IDs to add team members to")
    user_ids: List[int] = Field(..., description="User IDs to add as team members")
    role: SiteCurationTeamRole = Field(..., description="Role to assign to the team members")

    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_ids": ["KS-129AA34F", "KS-991D687B", "KS-ABC12345"],
                "user_ids": [1, 2, 3],
                "role": "CURATION_TEAM_MEMBER"
            }
        }
    }


class BulkTeamMembersResponse(BaseModel):
    """Response model for bulk team member operations"""
    role: str = Field(..., description="Role assigned to team members")
    status: str = Field(..., description="Status of the bulk operation")
    message: str = Field(..., description="Detailed message about the operation")


async def handler(form: BulkAddTeamMembersForm, db: DBSession):
    """Add team members to multiple sites at once. Duplicates are ignored."""
    try:
        if not form.user_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="No user IDs provided to add",
                data=None
            )

        # Validate which Kitsa IDs exist
        sites_result = await db.execute(
            select(SiteCurationMaster.kitsa_id).where(SiteCurationMaster.kitsa_id.in_(form.kitsa_ids))
        )
        valid_kitsa_ids = [row[0] for row in sites_result.all()]
        
        if not valid_kitsa_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided Kitsa IDs exist",
                data=None
            )

        # Validate which user IDs exist
        users_result = await db.execute(
            select(User.id).where(User.id.in_(form.user_ids))
        )
        valid_user_ids = [row[0] for row in users_result.all()]
        
        if not valid_user_ids:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="None of the provided user IDs exist",
                data=None
            )

        # Insert all associations, database will ignore duplicates
        # Unique constraint: (kitsa_id, user_id, role)
        # This allows same user to have multiple roles on same site
        # But prevents duplicate role assignments
        insert_stmt = insert(SiteCurationTeamMember).values([
            {"kitsa_id": kitsa_id, "user_id": user_id, "role": form.role}
            for kitsa_id in valid_kitsa_ids
            for user_id in valid_user_ids
        ])
        insert_stmt = insert_stmt.on_conflict_do_nothing(
            index_elements=['kitsa_id', 'user_id', 'role']
        )
        await db.execute(insert_stmt)
        await db.commit()

        message = f"Successfully added team members with role {form.role.value}"

        return BulkTeamMembersResponse(
            role=form.role.value,
            status=ResponseStatus.SUCCESS,
            message=message
        )

    except Exception as e:
        await db.rollback()
        logger.error(f"Error in bulk add team members: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error in bulk add team members: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = BulkAddTeamMembersForm(
        kitsa_ids=["KS-129AA34F", "KS-991D687B"],
        user_ids=[1, 2, 3],
        role="KITSA_SITE_OWNER"  # ( or "KITSA_SITE_OWNER")
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
