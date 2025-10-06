import logging
from typing import List
from pydantic import BaseModel, Field
from sqlalchemy import select, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus 
from common.sqlalchemy_models.sites.curation import SiteCurationTeamMember, SiteCurationTeamRole, SiteCurationMaster
from common.sqlalchemy_models.user.user import User

logger = logging.getLogger(__name__)


class TeamMemberUpdateRequest(BaseModel):
    """Request model for updating team members for a site curation"""
    kitsa_id: str = Field(..., description="The Kitsa ID of the site")
    role: SiteCurationTeamRole = Field(..., description="The role to assign to team members")
    user_ids: List[int] = Field(..., description="List of user IDs to assign with this role")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "kitsa_id": "KS-129AA34F",
                "role": "CURATION_TEAM_MEMBER",
                "user_ids": [1, 2, 3, 5]
            }
        }
    }


class TeamMemberInfo(BaseModel):
    """Information about a team member"""
    user_id: int
    role: str


class TeamMemberUpdateResponse(BaseModel):
    """Response model for team member update"""
    kitsa_id: str = Field(..., description="Kitsa ID of the site")
    role: str = Field(..., description="Role that was updated")
    team_members: List[TeamMemberInfo] = Field(..., description="Current team members with this role")
    added_count: int = Field(..., description="Number of team members added")
    removed_count: int = Field(..., description="Number of team members removed")
    unchanged_count: int = Field(..., description="Number of team members that remained")


async def handler(request: TeamMemberUpdateRequest, db: DBSession) -> StandardResponse:
    """
    Update team members for a site curation record.
    This will sync the team members list for the specified role:
    - Add new team members not currently in the list
    - Keep existing team members that are in the list
    - Remove team members not in the list
    """
    try:
        # First verify that the site exists
        site_result = await db.execute(
            select(SiteCurationMaster).where(SiteCurationMaster.kitsa_id == request.kitsa_id)
        )
        site = site_result.scalar_one_or_none()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site not found with Kitsa ID: {request.kitsa_id}",
                data=None
            )
        
        # Validate that all user_ids exist
        if request.user_ids:
            users_result = await db.execute(
                select(User.id).where(User.id.in_(request.user_ids))
            )
            existing_user_ids = {row[0] for row in users_result.all()}
            
            invalid_user_ids = set(request.user_ids) - existing_user_ids
            if invalid_user_ids:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Invalid user IDs: {sorted(invalid_user_ids)}",
                    data=None
                )
        
        # Get current team members with this role for this site
        current_members_result = await db.execute(
            select(SiteCurationTeamMember).where(
                SiteCurationTeamMember.kitsa_id == request.kitsa_id,
                SiteCurationTeamMember.role == request.role
            )
        )
        current_members = current_members_result.scalars().all()
        current_user_ids = {member.user_id for member in current_members}
        
        # Determine what changes to make
        requested_user_ids = set(request.user_ids)
        to_add = requested_user_ids - current_user_ids
        to_remove = current_user_ids - requested_user_ids
        unchanged = requested_user_ids & current_user_ids
        
        # Remove team members not in the list
        if to_remove:
            await db.execute(
                delete(SiteCurationTeamMember).where(
                    SiteCurationTeamMember.kitsa_id == request.kitsa_id,
                    SiteCurationTeamMember.role == request.role,
                    SiteCurationTeamMember.user_id.in_(to_remove)
                )
            )
        
        # Add new team members
        for user_id in to_add:
            new_member = SiteCurationTeamMember(
                kitsa_id=request.kitsa_id,
                user_id=user_id,
                role=request.role
            )
            db.add(new_member)
        
        await db.commit()
        
        # Get the final list of team members for response
        final_members_result = await db.execute(
            select(SiteCurationTeamMember).where(
                SiteCurationTeamMember.kitsa_id == request.kitsa_id,
                SiteCurationTeamMember.role == request.role
            )
        )
        final_members = final_members_result.scalars().all()
        
        team_member_list = [
            TeamMemberInfo(user_id=member.user_id, role=member.role.value)
            for member in final_members
        ]
        
        message = f"Successfully updated team members for site {request.kitsa_id} with role {request.role.value}: "
        message += f"added {len(to_add)}, removed {len(to_remove)}, unchanged {len(unchanged)}"
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=message,
            data=TeamMemberUpdateResponse(
                kitsa_id=request.kitsa_id,
                role=request.role.value,
                team_members=team_member_list,
                added_count=len(to_add),
                removed_count=len(to_remove),
                unchanged_count=len(unchanged)
            ).model_dump()
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error updating team members for site {request.kitsa_id}: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Failed to update team members: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test adding team members
    request = TeamMemberUpdateRequest(
        kitsa_id="KS-129AA34F",
        role=SiteCurationTeamRole.CURATION_TEAM_MEMBER,
        user_ids=[1, 2, 3]
    )
    
    # Test updating team members (adding some, removing others)
    request_update = TeamMemberUpdateRequest(
        kitsa_id="KS-129AA34F",
        role=SiteCurationTeamRole.CURATION_TEAM_MEMBER,
        user_ids=[2, 3, 4, 5]  # Keep 2,3 remove 1, add 4,5
    )
    
    # Test clearing all team members for a role
    request_clear = TeamMemberUpdateRequest(
        kitsa_id="KS-129AA34F",
        role=SiteCurationTeamRole.CURATION_TEAM_MEMBER,
        user_ids=[]
    )
    
    # Test with site owner role
    request_owner = TeamMemberUpdateRequest(
        kitsa_id="KS-129AA34F",
        role=SiteCurationTeamRole.KITSA_SITE_OWNER,
        user_ids=[1]
    )
    
    result = test_handler(handler, request_clear, stage='dev')
    print(result)
