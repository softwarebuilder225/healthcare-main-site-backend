import logging
from fastapi import HTTPException, status
from typing import Dict, Any, Optional, List
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User

# Set up logging
logger = logging.getLogger(__name__)

async def handler(search_params: Dict[str, Any], db: DBSession):
    """
    Get organizations that the user is a member of.
    """
    try:
        user_id = search_params.get("user_id")
        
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
            OrganizationMember.is_primary
        ).join(
            OrganizationMember,
            and_(
                OrganizationMember.org_id == Organization.id,
                OrganizationMember.user_id == user_id
            )
        )
        
        # Apply filters if provided
        name_filter = search_params.get("name")
        if name_filter:
            query = query.where(Organization.name.ilike(f"%{name_filter}%"))
        
        org_type_filter = search_params.get("org_type")
        if org_type_filter:
            # Handle both string and enum
            if isinstance(org_type_filter, str):
                query = query.where(Organization.org_type == OrgType(org_type_filter))
            else:
                query = query.where(Organization.org_type == org_type_filter)
        
        # Execute query
        result = await db.execute(query)
        orgs_with_roles = result.all()
        
        # Format response
        orgs_data = [
            {
                "id": org.id,
                "org_id": org.org_id,
                "name": org.name,
                "org_type": org.org_type.value,
                "description": org.description,
                "website": org.website,
                "logo_url": org.logo_url,
                "role": role.value,
                "is_active": is_primary
            }
            for org, role, is_primary in orgs_with_roles
        ]
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="User organizations retrieved successfully",
            data={
                "organizations": orgs_data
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