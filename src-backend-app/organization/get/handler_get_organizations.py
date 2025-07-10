import logging
from fastapi import HTTPException, status
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import and_, or_, func
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User
from common.utils.pagination import get_pagination_dict

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class GetOrganizationsForm(BaseModel):
    """Request parameters for retrieving organizations"""
    user_id     : int = Field(..., description="User ID making the request")
    org_uq_id   : Optional[str] = Field(None, description="Specific organization ID to fetch (partial match allowed)")
    name        : Optional[str] = Field(None, description="Filter by name (partial match)")
    org_type    : Optional[str] = Field(None, description="Filter by organization type")
    page        : int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit       : int = Field(50, gt=0,le=100, description="Results per page")
    admin_only  : bool = Field(False, description="If True, only return organizations where the user is an admin or superadmin")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_uq_id": None,
                "name": "Research",
                "org_type": "SMO",
                "page": 0,
                "limit": 50,
                "admin_only": False
            }
        }
    }

async def get_organizations(form: GetOrganizationsForm, db: DBSession, user_id: Optional[int] = None, admin_only: bool = False):
    """
    Get organizations with optional filters.
    - If user_id is provided, only returns organizations the user is a member of
    - If admin_only is True, only returns organizations where the user has admin/superadmin role
    """
    # Build the base query
    query = select(Organization)
    
    # If user_id is provided, join with OrganizationMember to filter by membership
    if user_id is not None:
        join_conditions = [
            OrganizationMember.org_id == Organization.id,
            OrganizationMember.user_id == user_id
        ]
        
        # If admin_only is True, also filter by admin/superadmin roles
        if admin_only:
            join_conditions.append(
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
            )
        
        query = query.join(OrganizationMember, and_(*join_conditions))
    
    # Apply filters if provided
    if form.org_uq_id:
        query = query.where(Organization.org_uq_id.ilike(f"%{form.org_uq_id}%"))

    if form.name:
        query = query.where(Organization.name.ilike(f"%{form.name}%"))
    
    if form.org_type:
        # Handle both string and enum
        org_type_filter = OrgType(form.org_type) if isinstance(form.org_type, str) else form.org_type
        query = query.where(Organization.org_type == org_type_filter)
    
    # Create count query before applying pagination
    count_query = select(func.count()).select_from(query.subquery())
    
    # Apply pagination to main query
    query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute queries
    result = await db.execute(query)
    organizations = result.scalars().all()
    
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Format the response
    orgs_data = []
    for org in organizations:
        org_dict = {
            "id": org.id,
            "org_uq_id": org.org_uq_id,
            "name": org.name,
            "org_type": org.org_type.value,
            "description": org.description,
            "website": org.website,
            "logo_url": org.logo_url,
            "address": {
                "address1": org.address1,
                "address2": org.address2,
                "city": org.city,
                "state": org.state,
                "postal_code": org.postal_code,
                "country": org.country
            },
            "contact": {
                "phone": org.phone,
                "email": org.email
            }
        }
               
        orgs_data.append(org_dict)
    
    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    # Determine message based on filtering
    if admin_only:
        message = "Organizations where user has admin role retrieved successfully"
    elif user_id is not None:
        message = "User organizations retrieved successfully"
    else:
        message = "Organizations retrieved successfully"
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=message,
        data={
            "organizations": orgs_data,
            "pagination": pagination
        }
    )

async def handler(form: GetOrganizationsForm, db: DBSession):
    """
    Get organizations where the current user has admin role.
    - Returns organizations where the user is an admin or superadmin
    """
    try:
        user_id = form.user_id
        admin_only = form.admin_only
        
        # Return organizations where the user has admin/superadmin role
        logger.info(f"User {user_id} - retrieving organizations where user has admin role")
        return await get_organizations(form, db, user_id=user_id, admin_only=admin_only)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving organizations: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving organizations"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving organizations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving organizations"
        )


    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetOrganizationsForm(
        user_id=5,
        name=None,
        org_uq_id='123',
        org_type='smo',
        page=0,  # Changed from offset to page
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)