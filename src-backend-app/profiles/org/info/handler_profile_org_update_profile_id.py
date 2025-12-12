import logging
import re
from fastapi import HTTPException, status
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import update

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

# Set up logging
logger = logging.getLogger(__name__)


# Define update request model
class UpdateOrgProfileForm(BaseModel):
    """Organization profile_id update request model"""
    profile_id: str = Field(..., min_length=1, max_length=255, description="Organization profile ID (URL slug)")
    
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
    user_id             : Optional[int] = Field(None, description="User ID making the request - Added by system")
    current_profile_id  : Optional[str] = Field(None, description="Current Profile ID - Added by system")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "profile_id": "global-clinical-research-organization"
            }
        }
    }


async def handler(profile_data: UpdateOrgProfileForm, db: DBSession):
    """
    Update profile_id for an organization.
    Organization admins/superadmins can update their own organization.
    Kitsa admins/superadmins can update any organization.
    
    Note: profile_id must be unique across all organizations.
    """
    try:
        user_id = profile_data.user_id
        active_org_id = profile_data.active_org_id
        current_profile_id = profile_data.current_profile_id
        new_profile_id = profile_data.profile_id

        # 1. Check if organization exists
        org_query = select(Organization).where(Organization.profile_id == current_profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {current_profile_id} not found",
                data=None
            )

        # 2. Check if new profile_id is already in use by another organization
        if new_profile_id != org.profile_id:
            existing_profile_query = select(Organization).where(Organization.profile_id == new_profile_id)
            existing_profile_result = await db.execute(existing_profile_query)
            existing_org = existing_profile_result.scalars().first()
            
            if existing_org:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Profile ID '{new_profile_id}' is already in use by another organization (ID: {existing_org.id})",
                    data=None
                )

        # 3. Check permissions
        is_kitsa_admin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin:
            # Check if the user's active org matches the target organization
            if active_org_id != org.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {current_profile_id}",
                    data=None
                )

            # If not Kitsa admin, check if user is admin/superadmin of this organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update organization profile_id. Organization admin or superadmin role required.",
                    data=None
                )

        # 4. Update profile_id
        old_profile_id = org.profile_id
        
        update_stmt = update(Organization).where(
            Organization.id == org.id
        ).values(profile_id=new_profile_id)
        
        await db.execute(update_stmt)
        await db.commit()

        # 5. Fetch updated organization
        updated_org_query = select(Organization).where(Organization.id == org.id)
        updated_org_result = await db.execute(updated_org_query)
        updated_org = updated_org_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Organization profile_id updated successfully from '{old_profile_id}' to '{new_profile_id}'",
            data={
                "org_id": org.id,
                "org_uq_id": updated_org.org_uq_id,
                "old_profile_id": old_profile_id,
                "new_profile_id": updated_org.profile_id
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization profile: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization profile information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization profile: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating organization profile information",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateOrgProfileForm(
        user_id=5,
        current_profile_id="old-org-id",
        active_org_id=1,
        profile_id="global-clinical-research-organization"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
