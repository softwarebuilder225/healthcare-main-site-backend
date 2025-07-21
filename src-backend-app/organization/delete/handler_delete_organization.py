import logging
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, delete

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User
from common.utils.util_user_permissions import check_kitsa_user_permissions

# Set up logging
logger = logging.getLogger(__name__)

# Define delete request model
class DeleteOrgForm(BaseModel):
    """Organization deletion request model"""
    user_id     : int = Field(..., description="User ID making the request - Added by system")
    org_uq_id   : str = Field(..., description="Organization ID to delete")
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "org_uq_id": "demo-org-123"
            }
        }
    }


async def handler(org_data: DeleteOrgForm, db: DBSession):
    """
    Delete an organization and all its associated memberships.
    Only Kitsa admins or superadmins can delete organizations.
    Cannot delete the Kitsa organization itself.
    """
    try:
        user_id     = org_data.user_id
        org_uq_id   = org_data.org_uq_id

        # Check if organization exists
        org_query = select(Organization).where(Organization.org_uq_id == org_uq_id)
        org_result = await db.execute(org_query)
        org = org_result.scalars().first()
        
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_uq_id} not found"
            )
        
        # Prevent deletion of Kitsa organization
        if org.org_type == OrgType.KITSA:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot delete the Kitsa organization"
            )
        
        # Check if user is a Kitsa admin or superadmin
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(user_id, org.id, db)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to delete this organization. Kitsa admin or superadmin role required."
            )
        
        
        # Store organization info for response before deletion
        org_info = {
            "id": org.id,
            "org_uq_id": org.org_uq_id,
            "name": org.name,
            "org_type": org.org_type.value
        }
        
        # Delete all organization memberships first (cascade delete)
        delete_members_stmt = delete(OrganizationMember).where(OrganizationMember.org_id == org.id)
        await db.execute(delete_members_stmt)
        
        # Delete the organization
        delete_org_stmt = delete(Organization).where(Organization.org_uq_id == org_uq_id)
        result = await db.execute(delete_org_stmt)
        
        # Check if any rows were affected
        if result.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with ID {org_uq_id} not found"
            )
        
        await db.commit()
        
        # Return success response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Organization deleted successfully",
            data=org_info
        )
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting organization: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting organization"
        )
    except Exception as e:
        await db.rollback()
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error deleting organization: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting organization"
        )
    

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = DeleteOrgForm(
        user_id=5,
        org_uq_id='demo-org-123'
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)