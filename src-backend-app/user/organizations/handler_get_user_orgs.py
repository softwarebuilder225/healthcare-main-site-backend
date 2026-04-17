import logging
from fastapi import HTTPException, status
from typing import Dict, Any, Optional, List
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

class GetUserOrgsForm(BaseModel):
    """Request parameters for retrieving user organizations"""
    user_id: int            = Field(..., description="User ID making the request")
    name: Optional[str]     = Field(None, description="Filter by organization name (partial match)")
    org_type: Optional[str] = Field(None, description="Filter by organization type")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "name": "Kitsa",
                "org_type": "startup"
            }
        }
    }

async def handler(form: GetUserOrgsForm, db: DBSession):
    """
    Get organizations that the user is a member of.
    """
    try:
        user_id = form.user_id
        
        # Check if user exists
        user_query = select(User).where(User.id == user_id)
        user_result = await db.execute(user_query)
        user = user_result.scalars().first()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found"
            )
        
        # Build query to get organizations the user is a member of
        query = select(
            Organization,
            OrganizationMember.role,
            OrganizationMember.is_active,
            OrganizationMember.is_public
        ).join(
            OrganizationMember,
            and_(
                OrganizationMember.org_id == Organization.id,
                OrganizationMember.user_id == user_id
            )
        )
        
        # Apply filters if provided
        if form.name:
            query = query.where(Organization.name.ilike(f"%{form.name}%"))
        
        if form.org_type:
            # Handle both string and enum
            if isinstance(form.org_type, str):
                query = query.where(Organization.org_type == OrgType(form.org_type))
            else:
                query = query.where(Organization.org_type == form.org_type)
        
        # Execute query
        result = await db.execute(query)
        orgs_with_roles = result.all()
        
        # Format response
        no_org = {
            "id": None,
            "name": "No Organization",
            "org_type": "no-org",
            "org_uq_id": "no-org",
            "description": "No Organization",
            "website": None,
            "logo_url": None,
            "role": "viewer" # Default role when no org is active
        }
        orgs_data = [
            {
                "id": org.id,
                "org_uq_id": org.org_uq_id,
                "name": org.name,
                "org_type": org.org_type.value,
                "logo_url": org.logo_url,
                "role": role.value,
                "is_active": is_active,
                "is_public": is_public,
                "profile_id": org.profile_id
            }
            for org, role, is_active, is_public in orgs_with_roles
        ]
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User organizations retrieved successfully",
            data={
                "orgs": [no_org, *orgs_data]
            }
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving user organizations: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving organizations"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving user organizations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving organizations"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetUserOrgsForm(
        user_id=2,
        # name="Kitsa",
        org_type="smo"
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)