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
    module      : str = Field(..., description="Module name to determine organization access logic")
    org_uq_id   : Optional[str] = Field(None, description="Specific organization ID to fetch (partial match allowed)")
    name        : Optional[str] = Field(None, description="Filter by name (partial match)")
    org_type    : Optional[str] = Field(None, description="Filter by organization type")
    page        : int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit       : int = Field(50, gt=0, le=100, description="Results per page")
    kitsa_admin : bool = Field(False, description="If True, return all organizations (requires Kitsa membership)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "module": "organization_management",
                "org_uq_id": None,
                "name": "Research",
                "org_type": "SMO",
                "page": 0,
                "limit": 50,
                "kitsa_admin": False
            }
        }
    }

async def _validate_kitsa_admin_access(user_id: int, db: DBSession) -> None:
    """
    Validate that the user has Kitsa admin access.
    
    Args:
        user_id: ID of the user to validate
        db: Database session
        
    Raises:
        HTTPException: If user doesn't have Kitsa admin access
    """
    # Get the Kitsa organization
    kitsa_org = await db.execute(select(Organization).where(Organization.org_type == OrgType.KITSA))
    kitsa_org = kitsa_org.scalars().first()
    
    if not kitsa_org:
        logger.error("Kitsa organization not found in database")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Kitsa organization configuration error"
        )
    
    # Check if user is a member of Kitsa organization
    is_kitsa_member = await db.execute(
        select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id, 
                OrganizationMember.user_id == user_id
            )
        )
    )
    
    if not is_kitsa_member.scalars().first():
        logger.error(f"User {user_id} attempted admin access without Kitsa membership")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not have permission to access all organizations"
        )

def _build_base_query(module: str, user_id: int, kitsa_admin: bool) -> select:
    """
    Build the base query based on module and access level.
    
    Args:
        module: Module name determining access logic
        user_id: ID of the requesting user
        kitsa_admin: Whether user has Kitsa admin privileges
        
    Returns:
        SQLAlchemy select query object
    """
    query = select(Organization)
    
    if module == "organization_management":
        if not kitsa_admin:
            # Standard users: only see organizations they're members of
            query = query.join(
                OrganizationMember, 
                and_(
                    OrganizationMember.org_id == Organization.id,
                    OrganizationMember.user_id == user_id
                )
            )
        # Kitsa admins: see all organizations (no join needed)
        
    elif module == "add_user":
        if not kitsa_admin:
            # Standard users: only see organizations where they have admin/superadmin role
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
        # Kitsa admins: see all organizations (no join needed)
    
    return query

def _apply_filters(query: select, form: GetOrganizationsForm) -> select:
    """
    Apply search filters to the query.
    
    Args:
        query: Base SQLAlchemy query
        form: Request form containing filter parameters
        
    Returns:
        Query with filters applied
    """
    if form.org_uq_id:
        query = query.where(Organization.org_uq_id.ilike(f"%{form.org_uq_id}%"))

    if form.name:
        query = query.where(Organization.name.ilike(f"%{form.name}%"))
    
    if form.org_type:
        # Handle both string and enum values
        org_type_filter = OrgType(form.org_type) if isinstance(form.org_type, str) else form.org_type
        query = query.where(Organization.org_type == org_type_filter)
    
    return query

def _format_organization_data(organizations: List[Organization]) -> List[Dict[str, Any]]:
    """
    Format organization data for API response.
    
    Args:
        organizations: List of Organization objects
        
    Returns:
        List of formatted organization dictionaries
    """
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
    
    return orgs_data

async def get_organizations(form: GetOrganizationsForm, db: DBSession) -> StandardResponse:
    """
    Get organizations with optional filters based on module and user permissions.
    
    Module behaviors:
    - organization_management: Full featured with pagination and filtering
    - add_user: Simple list without pagination (for dropdowns)
    
    Access levels:
    - kitsa_admin=True: See all organizations (requires Kitsa membership)
    - kitsa_admin=False: See organizations based on user membership/role
    """
    module = form.module
    user_id = form.user_id
    kitsa_admin = form.kitsa_admin
    
    response_data = {}
    
    # Validate Kitsa admin access if requested
    if kitsa_admin:
        await _validate_kitsa_admin_access(user_id, db)
    
    # Build base query based on module and access level
    query = _build_base_query(module, user_id, kitsa_admin)
    
    # Handle module-specific logic
    if module == "organization_management":
        # Apply filters for full-featured organization management
        query = _apply_filters(query, form)
        
        # Get count for pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await db.execute(count_query)
        total_count = count_result.scalar()
        
        # Apply pagination
        query = query.offset(form.page * form.limit).limit(form.limit)
        
        # Execute main query
        result = await db.execute(query)
        organizations = result.scalars().all()
        
        # Format data with pagination
        orgs_data = _format_organization_data(organizations)
        pagination = get_pagination_dict(
            total_count=total_count,
            page=form.page,
            limit=form.limit
        )
        
        response_data = {
            "organizations": orgs_data,
            "pagination": pagination
        }
        message = "Organizations retrieved successfully"
        
    elif module == "add_user":
        # Simple query without filters or pagination for dropdown usage
        result = await db.execute(query)
        organizations = result.scalars().all()
        
        # Format data without pagination
        orgs_data = _format_organization_data(organizations)
        response_data = {"organizations": orgs_data}
        message = "Organizations for user addition retrieved successfully"
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message=message,
        data=response_data
    )

async def handler(form: GetOrganizationsForm, db: DBSession):
    """
    FastAPI handler for organization retrieval.
    
    Supports multiple modules with different behaviors:
    - organization_management: Full-featured with search, filters, and pagination
    - add_user: Simple list for adding users to organizations
    """
    try:
        return await get_organizations(form, db)
            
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

    # Test organization management module
    request = GetOrganizationsForm(
        user_id=5,
        module="organization_management",
        page=0,
        limit=10,
        kitsa_admin=True 
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)