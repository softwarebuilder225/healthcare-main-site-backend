import logging
import re
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.sites.site import KitsaSite, OrganizationSiteAssociation
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)


# Define update request model
class UpdateSiteProfileForm(BaseModel):
    """Site profile_id update request model"""
    profile_id: str = Field(..., min_length=1, max_length=255, description="Site profile ID (URL slug)")
    
    @field_validator('profile_id')
    @classmethod
    def validate_profile_id(cls, v: str) -> str:
        """Validate that profile_id contains only alphanumeric characters, hyphens, and underscores"""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError(
                "Profile ID can only contain alphanumeric characters (a-z, A-Z, 0-9), hyphens (-), and underscores (_). "
                "Special characters and Unicode characters are not allowed."
            )
        return v
    
    # System fields - will be set by the route handler
    user_id: Optional[int] = Field(None, description="User ID making the request - Added by system")
    current_profile_id: Optional[str] = Field(None, description="Current Profile ID - Added by system")
    active_org_id: Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "profile_id": "memorial-hospital-research-center-boston-ma"
            }
        }
    }


async def handler(profile_data: UpdateSiteProfileForm, db: DBSession):
    """
    Update profile_id for a site.
    Organization admins/superadmins can update sites their org has access to.
    Kitsa admins/superadmins can update any site regardless of organization association.
    
    Note: profile_id must be unique across all sites.
    """
    try:
        user_id = profile_data.user_id
        current_profile_id = profile_data.current_profile_id
        active_org_id = profile_data.active_org_id
        new_profile_id = profile_data.profile_id

        # 1. Check if site exists
        site_query = select(KitsaSite).where(KitsaSite.profile_id == current_profile_id)
        site_result = await db.execute(site_query)
        site = site_result.scalars().first()
        
        if not site:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Site with profile ID {current_profile_id} not found",
                data=None
            )

        # 2. Check if new profile_id is already in use by another site
        if new_profile_id != site.profile_id:
            existing_profile_query = select(KitsaSite).where(KitsaSite.profile_id == new_profile_id)
            existing_profile_result = await db.execute(existing_profile_query)
            existing_site = existing_profile_result.scalars().first()
            
            if existing_site:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Profile ID '{new_profile_id}' is already in use by another site (ID: {existing_site.id})",
                    data=None
                )

        # 3. Check if user is a Kitsa admin/superadmin (they can update any site)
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
                    message=f"Organization does not have access to site with profile ID {current_profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update site profile_id. Organization admin or superadmin role required.",
                    data=None
                )

        # 4. Update profile_id
        old_profile_id = site.profile_id
        
        update_stmt = update(KitsaSite).where(
            KitsaSite.id == site.id
        ).values(profile_id=new_profile_id)
        
        await db.execute(update_stmt)
        await db.commit()

        # 5. Fetch updated site
        updated_site_query = select(KitsaSite).where(KitsaSite.id == site.id)
        updated_site_result = await db.execute(updated_site_query)
        updated_site = updated_site_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Site profile_id updated successfully from '{old_profile_id}' to '{new_profile_id}'",
            data={
                "site_id": site.id,
                "kitsa_id": updated_site.kitsa_id,
                "old_profile_id": old_profile_id,
                "new_profile_id": updated_site.profile_id
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating site profile: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating site profile information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating site profile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating site profile information",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateSiteProfileForm(
        user_id=5,
        current_profile_id="old-site-id",
        active_org_id=1,
        profile_id="memorial-hospital-research-center-boston-ma"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
