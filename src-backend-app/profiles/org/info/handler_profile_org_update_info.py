import logging
from pydantic import BaseModel, Field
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
class UpdateOrgInfoForm(BaseModel):
    """Organization basic information update request model"""
    name                : Optional[str] = Field(None, max_length=255, description="Organization name")
    description         : Optional[str] = Field(None, description="Organization description")
    logo_url            : Optional[str] = Field(None, max_length=512, description="Logo URL")
    is_profile_visible  : Optional[bool] = Field(None, description="Whether the organization profile is visible")
    
    # System fields - will be set by the route handler
    user_id             : Optional[int] = Field(None, description="User ID making the request - Added by system")
    profile_id          : Optional[str] = Field(None, description="Profile ID - Added by system")
    active_org_id       : Optional[int] = Field(None, description="Active organization ID - Added by system")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "name": "New York Medical Center",
                "description": "Leading medical research organization specializing in clinical trials",
                "logo_url": "https://example.com/logo.png",
                "is_profile_visible": True
            }
        }
    }


async def handler(info_data: UpdateOrgInfoForm, db: DBSession):
    """
    Update basic organization information (name, description, logo, visibility).
    Organization admins/superadmins can update their own organization.
    Kitsa admins/superadmins can update any organization.
    """
    try:
        user_id = info_data.user_id
        active_org_id = info_data.active_org_id
        profile_id = info_data.profile_id

        # 1. Check if the org exists
        org_query = select(Organization).where(Organization.profile_id == profile_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message=f"Profile with ID {profile_id} not found",
                data=None
            )

        # 2. Check if user is a Kitsa admin/superadmin (they can update any organization)
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(user_id, db)
        
        if not is_kitsa_admin_superadmin:
            # Check if the user's active org matches the target organization
            if active_org_id != org.id:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message=f"Organization does not have access to Organization profile with ID {profile_id}",
                    data=None
                )

            # Check user permissions - must be admin/superadmin of the organization
            has_permission = await check_org_admin_superadmin(user_id, active_org_id, db)
            
            if not has_permission:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="You don't have permission to update organization information. Organization admin or superadmin role required.",
                    data=None
                )

        # 3. Prepare update data - only include fields that are provided
        update_data = {}
        
        if info_data.name is not None:
            update_data['name'] = info_data.name
        if info_data.description is not None:
            update_data['description'] = info_data.description
        if info_data.logo_url is not None:
            update_data['logo_url'] = info_data.logo_url
        if info_data.is_profile_visible is not None:
            update_data['is_profile_visible'] = info_data.is_profile_visible

        # If there's nothing to update, return early
        if not update_data:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No organization data provided to update",
                data={"org_id": org.id}
            )

        # 4. Update organization fields
        update_stmt = update(Organization).where(Organization.id == org.id).values(**update_data)
        await db.execute(update_stmt)
        await db.commit()

        # 5. Fetch the updated organization to return in response
        updated_org_query = select(Organization).where(Organization.id == org.id)
        updated_org_result = await db.execute(updated_org_query)
        updated_org = updated_org_result.scalars().first()

        # 6. Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization information updated successfully",
            data={
                "org_id": org.id,
                "name": updated_org.name,
                "description": updated_org.description,
                "logo_url": updated_org.logo_url,
                "is_profile_visible": updated_org.is_profile_visible
            }
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error updating organization info: {str(dbe)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Database error occurred while updating organization information",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error updating organization info: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An error occurred while updating organization information",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = UpdateOrgInfoForm(
        user_id=73,
        profile_id="f8bece33-7201-4d6b-a44b-820351b24425",
        active_org_id=40,
        # name="Updated Medical Center",
        # description="Updated description for the medical center",
        # logo_url="https://example.com/new-logo.png",
        is_profile_visible=False
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)

