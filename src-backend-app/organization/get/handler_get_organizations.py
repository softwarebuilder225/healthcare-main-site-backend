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
from common.utils.util_user_permissions import check_kitsa_user_permissions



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
    kitsa_admin  : bool = Field(False, description="If True, return all organizations")
    add_user    : bool = Field(False, description="If True, add user to the organization if not already a member")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_uq_id": None,
                "name": "Research",
                "org_type": "SMO",
                "page": 0,
                "limit": 50,
                "kitsa_admin": False,
                "add_user": False
            }
        }
    }

async def get_organizations(form: GetOrganizationsForm, db: DBSession, user_id: Optional[int] = None, kitsa_admin: bool = False, add_user: bool = False) -> StandardResponse:
    """
    Get organizations with optional filters.
    - If user_id is provided, only returns organizations the user is a member of
    - If kitsa_admin is True, returns all organizations
    """
    # Build the base query
    query = select(Organization)

    if kitsa_admin:
        # Check if user is a part of Kitsa Org
        kitsa_org = await db.execute(select(Organization).where(Organization.org_type == OrgType.KITSA))
        kitsa_org = kitsa_org.scalars().first()
        
        is_kitsa_member = await db.execute(
            select(OrganizationMember).where(
                and_(OrganizationMember.org_id == kitsa_org.id, OrganizationMember.user_id == user_id)
            )
        )
        
        if not is_kitsa_member.scalars().first():
            logger.error(f"User {user_id} is not a member of Kitsa organization")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not have permission to access all organizations"
            )


    elif not kitsa_admin and user_id is not None:
        if add_user:
            query = query.join(
                OrganizationMember, 
                and_(
                    OrganizationMember.org_id == Organization.id,
                    OrganizationMember.user_id == user_id,
                    or_(
                        OrganizationMember.role == OrganizationRoleType.ADMIN,
                        OrganizationMember.role == OrganizationRoleType.SUPERADMIN
                    )
                )
            )
        else:
            query = query.join(
                OrganizationMember, 
                and_(
                    OrganizationMember.org_id == Organization.id,
                    OrganizationMember.user_id == user_id
                )
            )
    else:
        # This shouldn't happen in normal flow, but handle gracefully
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User ID is required for non-admin requests"
            )
    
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
    
    # Return response
    message = "Organizations retrieved successfully" if user_id is None else "User organizations retrieved successfully"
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
    Get organizations based on search parameters.
    - All users can see organizations they are members of
    - Kitsa admins and superadmins can see all organizations
    """
    try:
        user_id = form.user_id
        kitsa_admin = form.kitsa_admin
        add_user = form.add_user
        
        return await get_organizations(form, db, user_id=user_id, kitsa_admin=kitsa_admin, add_user=add_user)
            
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
        # name=None,
        # org_uq_id='kit',
        # org_type='smo',
        page=0,
        limit=10,
        kitsa_admin=True 
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)