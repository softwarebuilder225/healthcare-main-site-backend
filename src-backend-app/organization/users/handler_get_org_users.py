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
    org_uq_id   : Optional[str] = Field(None, description="Filter by organization unique ID (optional)")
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
    
    # Role filter - only apply if role is provided and we have OrganizationMember in the query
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
    
    # Organization filter (if provided) - filter on Organization.org_uq_id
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
    paginated_query = filtered_query.order_by(User.name).offset(offset).limit(form.limit)
    
    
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
    - kitsa_admin=True: Kitsa admins can see all users across all organizations (including users without organizations)
    - kitsa_admin=False: Regular users can see all users from organizations they are members of
    - org_uq_id is optional in both cases and can be used to filter results
    """
    try:
        user_id     = form.user_id
        org_uq_id   = form.org_uq_id
        kitsa_admin = form.kitsa_admin
        
        
        if kitsa_admin:
            # Check if user is a part of Kitsa Org
            kitsa_org = await db.execute(select(Organization).where(Organization.org_type == OrgType.KITSA))
            kitsa_org = kitsa_org.scalars().first()
            
            if not kitsa_org:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Kitsa organization not found"
                )
            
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

            # kitsa_admin=True: Include all users, including those without organizations
            # Use LEFT OUTER JOIN to include users without organizations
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
        
            return await get_filtered_users(base_query, form, db)        

        else:
            # Non-Kitsa admin - get users from all organizations the user is a member of
            
            # First, get all organizations the user is a member of
            user_orgs_query = select(OrganizationMember.org_id).where(
                OrganizationMember.user_id == user_id
            )
            user_orgs_result = await db.execute(user_orgs_query)
            user_org_ids = [row[0] for row in user_orgs_result.all()]
            
            if not user_org_ids:
                # User is not a member of any organization
                return StandardResponse(
                    status=ResponseStatus.SUCCESS,
                    message="No organizations found for user",
                    data={
                        "organizations": [],
                        "pagination": get_pagination_dict(total_count=0, page=form.page, limit=form.limit)
                    }
                )
            
            # Build base query to get users from all organizations the requesting user is a member of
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
            ).where(
                OrganizationMember.org_id.in_(user_org_ids)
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
        user_id=1,
        # org_uq_id="kitsa",
        # role="admin",
        # email="gmail.com",
        # name="Banga",
        page=0,
        limit=100,
        kitsa_admin=False  # Test with kitsa_admin=False to see users from user's orgs
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)