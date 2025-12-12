"""
Handler for deleting a site team member.
"""

import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import SiteTeamMember, KitsaSite, OrganizationSiteAssociation
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)


class DeleteSiteMemberForm(BaseModel):
    """Request model for deleting a site team member"""
    member_id: int = Field(..., description="ID of the team member to delete")

    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "member_id": 123
            }
        }
    }


async def handler(request: DeleteSiteMemberForm, db: DBSession):
    """
    Delete a site team member.
    Organization admins/superadmins can delete members from sites their org has access to.
    Kitsa admins/superadmins can delete members from any site regardless of organization association.
    """
    try:
        user_id = request.user_id
        active_org_id = request.active_org_id
        
        # 1. Get the existing member with site information
        member_query = (
            select(SiteTeamMember)
            .where(SiteTeamMember.id == request.member_id)
            .options(joinedload(SiteTeamMember.site))
        )
        member_result = await db.execute(member_query)
        member = member_result.scalars().first()
        
        if not member:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Team member not found with id: {request.member_id}",
                data=None
            )
        
        # Get the associated site
        site = member.site
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Associated site not found for this team member",
                data=None
            )
        
        # 2. Check if user is a Kitsa admin/superadmin (they can delete members from any site)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # If not Kitsa admin, check organization-site association and org permissions
            
            # Check if the organization has access to this site
            org_site_query = select(OrganizationSiteAssociation).where(
                and_(
                    OrganizationSiteAssociation.org_id == active_org_id,
                    OrganizationSiteAssociation.site_id == site.id
                )
            )
            org_site_result = await db.execute(org_site_query)
            org_site_association = org_site_result.scalars().first()
            
            if not org_site_association:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to this site",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to delete site team members. Organization admin or superadmin role required.",
                    data=None
                )
        
        # 3. Store member info before deletion for response
        deleted_member_info = {
            "id": member.id,
            "display_name": member.display_name,
            "full_name": member.full_name,
            "role": member.role,
            "site_id": member.site_id
        }
        
        # 4. Delete the member
        await db.delete(member)
        await db.commit()
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Site team member deleted successfully",
            data={
                "deleted_member": deleted_member_info
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting site team member: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while deleting site team member",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Error deleting site team member: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error deleting site team member: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test deletion
    request = DeleteSiteMemberForm(
        member_id=1,
        user_id=5,
        active_org_id=1
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
