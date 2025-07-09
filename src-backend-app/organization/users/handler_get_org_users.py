import logging
from fastapi                            import HTTPException, status
from typing                             import Dict, Any, Optional, List, Tuple
from sqlalchemy.future                  import select
from sqlalchemy.exc                     import SQLAlchemyError
from sqlalchemy                         import and_, or_, func, join, outerjoin
from sqlalchemy.sql import Select
from pydantic                           import BaseModel, Field

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org  import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User
from common.utils.pagination            import get_pagination_dict

# Import the permissions check function
from common.utils.util_user_permissions import check_kitsa_user_permissions

# Set up logging
logger = logging.getLogger(__name__)

class GetOrgUsersForm(BaseModel):
    """Request parameters for retrieving organization users"""
    user_id     : int = Field(..., description="User ID making the request")
    org_uq_id   : Optional[str] = Field(None, description="Filter by organization unique ID")
    role        : Optional[str] = Field(None, description="Filter by role (admin, member, viewer, superadmin)")
    email       : Optional[str] = Field(None, description="Filter by email (partial match)")
    name        : Optional[str] = Field(None, description="Filter by name (partial match)")
    page        : int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit       : int = Field(50, gt=0, le=100, description="Results per page")
    kitsa_admin : bool = Field(False, description="Whether user is coming from kitsa_admin page (can see all users including No Org users)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "org_uq_id": "kitsa",
                "role": "admin",
                "email": "user@example.com",
                "name": "John",
                "page": 0,
                "limit": 50,
                "kitsa_admin": False
            }
        }
    }

def apply_filters_to_query(query: Select, form: GetOrgUsersForm, org_id_filter: Optional[int] = None) -> Select:
    """Apply common filters to any query"""
    
    # Role filter
    if form.role:
        if isinstance(form.role, str):
            query = query.where(OrganizationMember.role == OrganizationRoleType(form.role))
        else:
            query = query.where(OrganizationMember.role == form.role)
    
    # Email filter
    if form.email:
        query = query.where(User.email.ilike(f"%{form.email}%"))
    
    # Name filter
    if form.name:
        query = query.where(User.name.ilike(f"%{form.name}%"))
    
    # Organization filter (if provided) - filter on Organization.org_uq_id, not OrganizationMember.org_uq_id
    if form.org_uq_id:
        query = query.where(Organization.org_uq_id.ilike(f"%{form.org_uq_id}%"))
    
    return query

async def get_filtered_users(
    base_query: Select,
    form: GetOrgUsersForm,
    db: DBSession,
) -> StandardResponse:
    """
    Generic function to get filtered users with pagination
    
    Args:
        base_query: Base query for selecting users
        form: Request form with filters and pagination
        db: Database session
    """
    
    # Apply filters to main query
    filtered_query = apply_filters_to_query(base_query, form)
    
    # Create count query from filtered query
    count_query = select(func.count()).select_from(filtered_query.subquery())
    
    # Execute count query
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Apply pagination to filtered query
    offset = form.page * form.limit
    paginated_query = filtered_query.offset(offset).limit(form.limit)
    
    # Execute main query
    result = await db.execute(paginated_query)
    raw_data = result.all()
    
    # Group users by organization
    organizations_map = {}
    
    for row in raw_data:
        
        user, role, org_id, org_uq_id, org_name = row
        
        # Handle users without organizations
        if org_id is None:
            org_id    = "no_org"
            org_uq_id = "no_org_uq_id"
            org_name  = "No Organization"
        
        # Initialize organization if not exists
        if org_id not in organizations_map:
            organizations_map[org_id] = {
                "org_id"    : org_id,
                "org_uq_id" : org_uq_id,
                "name"      : org_name,
                "users"     : []
            }
        
        # Add user to organization (avoid duplicates)
        user_exists = any(u["user_id"] == user.id for u in organizations_map[org_id]["users"])
        if not user_exists:
            organizations_map[org_id]["users"].append({
                "user_id"           : user.id,
                "name"              : user.name,
                "email"             : user.email,
                "role"              : role.value if role else None,
                "is_email_verified" : user.is_email_verified
            })
    
    # Convert map to list
    organizations_data = list(organizations_map.values())
    
    # Get pagination metadata
    pagination = get_pagination_dict(
        total_count=total_count,
        page=form.page,
        limit=form.limit
    )
    
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Users retrieved successfully",
        data={
            "organizations": organizations_data,
            "pagination": pagination
        }
    )

async def handler(form: GetOrgUsersForm, db: DBSession):
    """
    Get users with optional filtering.
    - Kitsa admins/superadmins can get all users across all organizations
    - Non-Kitsa admins must provide org_uq_id and can only see users of that organization (if they're a member)
    - kitsa_admin parameter controls whether to include users without organizations:
      * kitsa_admin=False: Only show users belonging to organizations
      * kitsa_admin=True: Also show users without organizations ("No Org" users)
    """
    try:
        user_id     = form.user_id
        org_uq_id   = form.org_uq_id
        
        # Check if user is a Kitsa admin/superadmin
        # Use a dummy org_id (1) since we only care about Kitsa admin check
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(
            user_id, 1, db, require_admin=False
        )
        
        if is_kitsa_admin or is_kitsa_superadmin:
            # Kitsa admin/superadmin - can see all users across all organizations
            
            if form.kitsa_admin:
                # kitsa_admin=True: Include users without organizations (outerjoin)
                base_query = select(
                    User,
                    OrganizationMember.role,
                    Organization.id.label("org_id"),
                    Organization.org_uq_id.label("org_uq_id"),
                    Organization.name.label("org_name")
                ).outerjoin(
                    OrganizationMember,
                    OrganizationMember.user_id == User.id
                ).outerjoin(
                    Organization,
                    Organization.id == OrganizationMember.org_id
                )
            else:
                # kitsa_admin=False: Only users belonging to organizations (join)
                base_query = select(
                    User,
                    OrganizationMember.role,
                    Organization.id.label("org_id"),
                    Organization.org_uq_id.label("org_uq_id"),
                    Organization.name.label("org_name")
                ).join(
                    OrganizationMember,
                    OrganizationMember.user_id == User.id
                ).join(
                    Organization,
                    Organization.id == OrganizationMember.org_id
                )
            
            return await get_filtered_users(base_query, form, db)        
        else:
            # Non-Kitsa admin - org_uq_id is mandatory
            # They can only see users in their specific organization regardless of kitsa_admin parameter
            if not org_uq_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Organization ID (org_uq_id) is required for non-Kitsa admins"
                )
            
            # Convert org_uq_id to org_id
            org_query = select(Organization).where(Organization.org_uq_id == org_uq_id)
            org_result = await db.execute(org_query)
            org = org_result.scalars().first()
            
            if not org:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Organization with ID {org_uq_id} not found"
                )
            
            org_id = org.id
            
            # Check if user is at least a member of the organization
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
                    detail="You don't have permission to view users in this organization"
                )
            
            # Build base query for the specific organization
            # Non-Kitsa admins always use join (only organization members)
            base_query = select(
                User, 
                OrganizationMember.role,
                Organization.id.label("org_id"),
                Organization.org_uq_id.label("org_uq_id"),
                Organization.name.label("org_name")
            ).join(
                OrganizationMember,
                and_(
                    OrganizationMember.user_id == User.id,
                    OrganizationMember.org_id == org_id
                )
            ).join(
                Organization,
                Organization.id == OrganizationMember.org_id
            )
            
            return await get_filtered_users(base_query, form, db)
            
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving users: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving users"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        logger.error(f"Unexpected error retrieving users: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred retrieving users"
        )

if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = GetOrgUsersForm(
        user_id=5,
        # org_uq_id="kitsa",
        # role="admin",
        # email="gmail.com",
        # name="Banga",
        page=0,
        limit=10,
        kitsa_admin=True  # Test with kitsa_admin=True to see No Org users
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)