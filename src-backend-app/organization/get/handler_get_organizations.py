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

class GetOrganizationsForm(BaseModel):
    """Request parameters for retrieving organizations"""
    user_id: int = Field(..., description="User ID making the request")
    org_id: Optional[int] = Field(None, description="Specific organization ID to fetch")
    name: Optional[str] = Field(None, description="Filter by name (partial match)")
    org_type: Optional[str] = Field(None, description="Filter by organization type")
    page: int = Field(0, ge=0, description="Page number (0-based indexing)")  # Changed from offset to page
    limit: int = Field(50, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_id": None,
                "name": "Research",
                "org_type": "RESEARCH",
                "page": 0,  # Changed from offset to page
                "limit": 50
            }
        }
    }

async def handler(form: GetOrganizationsForm, db: DBSession):
    """
    Get organizations based on search parameters.
    - All users can see organizations they are members of
    - Kitsa admins and superadmins can see all organizations
    """
    try:
        user_id = form.user_id
        
        # Check if specific org_id is requested
        if form.org_id:
            return await get_specific_organization(form.org_id, user_id, db)
        
        # First, check if user is a Kitsa admin or superadmin (they can see all orgs)
        kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
        kitsa_result = await db.execute(kitsa_org_query)
        kitsa_org = kitsa_result.scalars().first()
        
        if not kitsa_org:
            # If Kitsa org doesn't exist, just return user's organizations
            return await get_user_organizations(user_id, form, db)
        
        # Check if user is an admin in Kitsa organization
        admin_check_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
            )
        )
        admin_check_result = await db.execute(admin_check_query)
        is_kitsa_admin = admin_check_result.scalars().first()
        
        if is_kitsa_admin:
            # Kitsa admins and superadmins can see all organizations
            return await get_all_organizations(form, db)
        else:
            # Regular users can only see organizations they belong to
            return await get_user_organizations(user_id, form, db)
            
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

async def get_specific_organization(org_id: int, user_id: int, db: DBSession):
    """Get a specific organization by ID and verify user access"""
    # First check if the organization exists
    org_query = select(Organization).where(Organization.id == org_id)
    org_result = await db.execute(org_query)
    org = org_result.scalars().first()
    
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization with ID {org_id} not found"
        )
    
    # Check if user is a Kitsa admin/superadmin
    kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
    kitsa_result = await db.execute(kitsa_org_query)
    kitsa_org = kitsa_result.scalars().first()
    
    if kitsa_org:
        admin_check_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
            )
        )
        admin_check_result = await db.execute(admin_check_query)
        is_kitsa_admin = admin_check_result.scalars().first()
        
        if is_kitsa_admin:
            # Kitsa admins can see any organization
            return create_org_response(org)
    
    # Check if user is a member of the requested organization
    member_check_query = select(OrganizationMember).where(
        and_(
            OrganizationMember.org_id == org_id,
            OrganizationMember.user_id == user_id
        )
    )
    member_check_result = await db.execute(member_check_query)
    is_member = member_check_result.scalars().first()
    
    if not is_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to view this organization"
        )
    
    return create_org_response(org)

async def get_all_organizations(form: GetOrganizationsForm, db: DBSession):
    """Get all organizations with optional filters (for Kitsa admins/superadmins)"""
    # Build the query with filters
    query = select(Organization)
    
    # Apply filters if provided
    if form.name:
        query = query.where(Organization.name.ilike(f"%{form.name}%"))
    
    if form.org_type:
        # Handle both string and enum
        if isinstance(form.org_type, str):
            query = query.where(Organization.org_type == OrgType(form.org_type))
        else:
            query = query.where(Organization.org_type == form.org_type)
    
    # Apply pagination (changed from offset to page-based)
    query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute query
    result = await db.execute(query)
    organizations = result.scalars().all()
    
    # Count total results for pagination
    count_query = select(func.count()).select_from(Organization)
    if form.name:
        count_query = count_query.where(Organization.name.ilike(f"%{form.name}%"))
    if form.org_type:
        if isinstance(form.org_type, str):
            count_query = count_query.where(Organization.org_type == OrgType(form.org_type))
        else:
            count_query = count_query.where(Organization.org_type == form.org_type)
            
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Format the response
    orgs_data = [
        {
            "id": org.id,
            "org_id": org.org_id,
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
        for org in organizations
    ]
    
    # Get pagination metadata as a dictionary
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    # Return clean JSON response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Organizations retrieved successfully",
        data={
            "organizations": orgs_data,
            "pagination": pagination
        }
    )

async def get_user_organizations(user_id: int, form: GetOrganizationsForm, db: DBSession):
    """Get organizations that the user is a member of, with optional filters"""
    # Join Organization and OrganizationMember to get user's organizations
    query = select(Organization).join(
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
    
    # Apply pagination (changed from offset to page-based)
    query = query.offset(form.page * form.limit).limit(form.limit)
    
    # Execute query
    result = await db.execute(query)
    organizations = result.scalars().all()
    
    # Count total results for pagination
    count_query = select(func.count()).select_from(Organization).join(
        OrganizationMember, 
        and_(
            OrganizationMember.org_id == Organization.id,
            OrganizationMember.user_id == user_id
        )
    )
    
    if form.name:
        count_query = count_query.where(Organization.name.ilike(f"%{form.name}%"))
    if form.org_type:
        if isinstance(form.org_type, str):
            count_query = count_query.where(Organization.org_type == OrgType(form.org_type))
        else:
            count_query = count_query.where(Organization.org_type == form.org_type)
            
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Now get the user's role in each organization
    orgs_with_roles = []
    for org in organizations:
        # Get user's role in this organization
        role_query = select(OrganizationMember.role).where(
            and_(
                OrganizationMember.org_id == org.id,
                OrganizationMember.user_id == user_id
            )
        )
        role_result = await db.execute(role_query)
        role = role_result.scalar()
        
        orgs_with_roles.append({
            "id": org.id,
            "org_id": org.org_id,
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
            },
            "user_role": role.value if role else None
        })
    
    # Replace wrapper_key with resource_name
    # Get pagination metadata as a dictionary
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    # Return clean JSON response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="User organizations retrieved successfully",
        data={
            "organizations": orgs_with_roles,
            "pagination": pagination
        }
    )

def create_org_response(org: Organization):
    """Format a single organization for response"""
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Organization retrieved successfully",
        data={
            "id": org.id,
            "org_id": org.org_id,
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
    )

    
if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetOrganizationsForm(
        user_id=5,
        name=None,
        org_type=None,
        page=0,  # Changed from offset to page
        limit=10
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)