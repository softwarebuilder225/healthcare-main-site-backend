"""
Handler for retrieving organization team members data formatted for frontend display.
Returns all team members associated with an organization.
"""

import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization


logger = logging.getLogger(__name__)


class OrgMembersDetailForm(BaseModel):
    """Request model for retrieving organization team members"""
    profile_id: Optional[str] = Field(None, description="Profile ID of the organization")
    
    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "example-org-profile-id"
            }
        }
    }


async def handler(request: OrgMembersDetailForm, db: DBSession):
    """
    Get organization team members data.
    Returns a list of all team members with their details including display names.
    Organization admins/superadmins can view their organization's team members.
    Kitsa admins/superadmins can view any organization's team members.
    """
    try:
        # 1. Get organization based on profile_id with team members eagerly loaded
        if not request.profile_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="profile_id must be provided",
                data=None
            )
        
        org_query = (
            select(Organization)
            .where(Organization.profile_id == request.profile_id)
            .options(joinedload(Organization.team_members))
        )
        
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Organization not found",
                data=None
            )

        # 2. Format team members data
        members_data = []
        for member in org.team_members:
            member_dict = {
                "id": member.id,
                "display_name": member.display_name,  # Uses the @property from model
                "full_name": member.full_name,
                "first_name": member.first_name,
                "last_name": member.last_name,
                "middle_name": member.middle_name,
                "title": member.title,
                "email": member.email,
                "phone": member.phone,
                "mobile_phone": member.mobile_phone,
                "department": member.department,
                "role": member.role,
                "job_title": member.job_title,
                "is_active": member.is_active,
                "credentials": member.credentials,
                "qualifications": member.qualifications,
                "social_profiles": member.social_profiles,
                "cv_url": member.cv_url,
                "cv_filename": member.cv_filename,
                "cv_info": member.cv_info,
                "tags": member.tags,
                "notes": member.notes,
                "external_references": member.external_references
            }
            members_data.append(member_dict)
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization team members retrieved successfully",
            data={
                "org_id": org.id,
                "profile_id": org.profile_id,
                "org_uq_id": org.org_uq_id,
                "members": members_data,
                "total_members": len(members_data)
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving organization team members: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving organization team members: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test retrieval
    request = OrgMembersDetailForm(
        profile_id="kitsa",
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
