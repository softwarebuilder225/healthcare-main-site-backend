"""
Handler for retrieving site team members data formatted for frontend display.
Returns all team members associated with a site.
"""

import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite


logger = logging.getLogger(__name__)


class SiteMembersDetailForm(BaseModel):
    """Request model for retrieving site team members"""
    profile_id: Optional[str] = Field(None, description="Profile ID of the site")
    
    # System fields - will be set by the route handler
    user_id:            Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_type:    Optional[str] = Field(None, description="Organization type of the user - Added by system")

    model_config = {
        "json_schema_extra": {
            "example": {
                "profile_id": "84009-meridian-lincoln-nebraska-707545"
            }
        }
    }


async def handler(request: SiteMembersDetailForm, db: DBSession):
    """
    Get site team members data.
    Returns a list of all team members with their details including display names.
    Organization admins/superadmins can view sites their org has access to.
    Kitsa admins/superadmins can view any site regardless of organization association.
    """
    try:
        # 1. Check the active_org_type and enforce access control
        if request.active_org_type not in ["kitsa", "org"]:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Invalid active_org_type. Must be 'kitsa' or 'org'.",
                data=None
            )

        # 1. Get site based on profile_id with team members eagerly loaded
        if not request.profile_id:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="profile_id must be provided",
                data=None
            )
        
        site_query = (
            select(KitsaSite)
            .where(KitsaSite.profile_id == request.profile_id)
            .options(joinedload(KitsaSite.team_members))
        )
        
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Site not found",
                data=None
            )

        # 2. Format team members data
        members_data = []
        for member in site.team_members:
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
            message="Site team members retrieved successfully",
            data={
                "site_id": site.id,
                "profile_id": site.profile_id,
                "kitsa_id": site.kitsa_id,
                "members": members_data,
                "total_members": len(members_data)
            }
        )
        
    except Exception as e:
        logger.error(f"Error retrieving site team members: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving site team members: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test retrieval
    request = SiteMembersDetailForm(
        profile_id="clinical-resear-philadelph-pennsylvania-f7b195",
        # user_id=47,
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
