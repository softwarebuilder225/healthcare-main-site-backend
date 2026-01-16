import logging
from fastapi                            import HTTPException, status
from typing                             import Dict, Any, Optional
from sqlalchemy.future                  import select
from sqlalchemy.exc                     import SQLAlchemyError
from sqlalchemy                         import and_, or_, func
from sqlalchemy.sql import Select
from pydantic                           import BaseModel, Field

from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org  import OrganizationMember, OrganizationRoleType,OrgType,Organization
from common.sqlalchemy_models.user.user import User
from common.utils.pagination            import get_pagination_dict

# Set up logging
logger = logging.getLogger(__name__)

class GetOrgUsersForm(BaseModel):
    """Request parameters for retrieving organization users"""
    user_id         : int = Field(..., description="User ID making the request")
    active_org_id   : int = Field(..., description="Active organization ID for the user")
    role            : Optional[str] = Field(None, description="Filter by role (admin, member, viewer, superadmin)")
    email           : Optional[str] = Field(None, description="Filter by email (partial match)")
    name            : Optional[str] = Field(None, description="Filter by name (partial match)")
    page            : int = Field(0, ge=0, description="Page number (0-based indexing)")
    limit           : int = Field(50, gt=0, le=100, description="Results per page")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 1,
                "active_org_id" : 1,
                "role": "admin",
                "email": "user@example.com",
                "name": "John",
                "page": 0,
                "limit": 50
            }
        }
    }

def apply_filters_to_query(query: Select, form: GetOrgUsersForm) -> Select:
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
    
    # Prepare users list (no grouping by organization)
    users = []
    for row in raw_data:
        user, role, is_kitsa_admin = row
        users.append({
            "user_id"           : user.id,
            "name"              : user.name,
            "email"             : user.email,
            "role"              : role.value if role else None,
            "is_email_verified" : user.is_email_verified,
            "is_kitsa_admin"    : is_kitsa_admin
        })
    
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
            "users": users,
            "pagination": pagination
        }
    )

async def handler(form: GetOrgUsersForm, db: DBSession):
    """
    Get users with optional filtering.
    """
    try:
        active_org_id   = form.active_org_id

        if not active_org_id:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No active organization found for user",
                data={
                    "organizations": [],
                    "pagination": get_pagination_dict(total_count=0, page=form.page, limit=form.limit)
                }
            )
        # Subquery to check if user is a Kitsa admin (single efficient query)
        kitsa_admin_subquery = select(1).select_from(OrganizationMember).join(
            Organization,
            Organization.id == OrganizationMember.org_id
        ).where(
            and_(
                OrganizationMember.user_id == User.id,
                Organization.org_type == OrgType.KITSA,
                OrganizationMember.role.in_([
                    OrganizationRoleType.SUPERADMIN,
                    OrganizationRoleType.ADMIN
                ])
            )
        ).exists()

        base_query = select(
            User,
            OrganizationMember.role,
            kitsa_admin_subquery.label('is_kitsa_admin')
        ).join(
            OrganizationMember,
            OrganizationMember.user_id == User.id
        ).where(
            OrganizationMember.org_id == active_org_id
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
        user_id=105,
        active_org_id=105,
        # org_uq_id="kitsa",
        # role="admin",
        # email="gmail.com",
        # name="Banga",
        page=0,
        limit=100
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)