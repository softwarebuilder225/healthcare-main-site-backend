import logging
from fastapi                            import HTTPException, status
from typing                             import Dict, Any, Optional, List
from sqlalchemy.future                  import select
from sqlalchemy.exc                     import SQLAlchemyError
from sqlalchemy                         import and_, or_, func, join, outerjoin


from common.db.dependencies             import DBSession
from common.models.api_models           import StandardResponse, ResponseStatus
from common.sqlalchemy_models.user.org  import Organization, OrganizationMember, OrgType, OrganizationRoleType
from common.sqlalchemy_models.user.user import User
from common.utils.pagination            import get_pagination_dict

# Import the permissions check function
from organization.users.handler_manage_org_users import check_permissions

# Set up logging
logger = logging.getLogger(__name__)

async def handler(search_params: Dict[str, Any], db: DBSession):
    """
    Get users with optional filtering.
    - Kitsa admins/superadmins can get all users across all organizations
    - Organization admins can only see users in their organization
    """
    try:
        user_id = search_params.get("user_id")
        org_id = search_params.get("org_id")
        
        # If org_id provided, check permissions for that org
        if org_id:
            # Check if organization exists
            org_query = select(Organization).where(Organization.id == org_id)
            org_result = await db.execute(org_query)
            org = org_result.scalars().first()
            
            if not org:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Organization with ID {org_id} not found"
                )
            
            # Check permissions for the specified organization
            has_permission, is_kitsa_admin, _ = await check_permissions(
                user_id, org_id, db, require_admin=False
            )
            
            if not has_permission:
                # Check if user is at least a member of the org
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
            
            # If we get here, the user is at least a member of the org
            # Get users for the specified organization
            return await get_users_for_organization(org_id, search_params, db)
        
        # No org_id specified, so try to get all users across orgs
        # Need to check if user is a Kitsa admin/superadmin
        kitsa_org_query = select(Organization).where(Organization.org_type == OrgType.KITSA)
        kitsa_result = await db.execute(kitsa_org_query)
        kitsa_org = kitsa_result.scalars().first()
        
        if not kitsa_org:
            # No Kitsa org found, return an error
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Kitsa organization not found in the system"
            )
        
        # Check if user is a Kitsa admin/superadmin
        admin_check_query = select(OrganizationMember).where(
            and_(
                OrganizationMember.org_id == kitsa_org.id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.role.in_([OrganizationRoleType.ADMIN, OrganizationRoleType.SUPERADMIN])
            )
        )
        admin_check_result = await db.execute(admin_check_query)
        is_kitsa_admin = admin_check_result.scalars().first()
        
        if not is_kitsa_admin:
            # Not a Kitsa admin, return only organizations where user is an admin
            return await get_users_for_user_admin_orgs(user_id, search_params, db)
        
        # User is a Kitsa admin/superadmin, get all users across all organizations
        return await get_all_users(search_params, db)
            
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

async def get_users_for_organization(org_id: int, search_params: Dict[str, Any], db: DBSession):
    """Get users for a specific organization with optional filtering"""
    
    # Start building query by joining User and OrganizationMember
    query = select(
        User, 
        OrganizationMember.role
    ).join(
        OrganizationMember,
        and_(
            OrganizationMember.user_id == User.id,
            OrganizationMember.org_id == org_id
        )
    )
    
    # Apply filters
    role_filter = search_params.get("role")
    if role_filter:
        if isinstance(role_filter, str):
            query = query.where(OrganizationMember.role == OrganizationRoleType(role_filter))
        else:
            query = query.where(OrganizationMember.role == role_filter)
    
    email_filter = search_params.get("email")
    if email_filter:
        query = query.where(User.email.ilike(f"%{email_filter}%"))
    
    name_filter = search_params.get("name")
    if name_filter:
        query = query.where(User.name.ilike(f"%{name_filter}%"))
    
    # Get count for pagination
    count_query = select(func.count()).select_from(
        select(User.id).join(
            OrganizationMember,
            and_(
                OrganizationMember.user_id == User.id,
                OrganizationMember.org_id == org_id
            )
        ).subquery()
    )
    
    # Apply the same filters to count query
    if role_filter:
        if isinstance(role_filter, str):
            count_query = select(func.count()).select_from(
                select(User.id).join(
                    OrganizationMember,
                    and_(
                        OrganizationMember.user_id == User.id,
                        OrganizationMember.org_id == org_id,
                        OrganizationMember.role == OrganizationRoleType(role_filter)
                    )
                ).subquery()
            )
        else:
            count_query = select(func.count()).select_from(
                select(User.id).join(
                    OrganizationMember,
                    and_(
                        OrganizationMember.user_id == User.id,
                        OrganizationMember.org_id == org_id,
                        OrganizationMember.role == role_filter
                    )
                ).subquery()
            )
    
    if email_filter:
        count_query = select(func.count()).select_from(
            select(User.id).join(
                OrganizationMember,
                and_(
                    OrganizationMember.user_id == User.id,
                    OrganizationMember.org_id == org_id
                )
            ).where(
                User.email.ilike(f"%{email_filter}%")
            ).subquery()
        )
    
    if name_filter:
        count_query = select(func.count()).select_from(
            select(User.id).join(
                OrganizationMember,
                and_(
                    OrganizationMember.user_id == User.id,
                    OrganizationMember.org_id == org_id
                )
            ).where(
                User.name.ilike(f"%{name_filter}%")
            ).subquery()
        )
    
    # Execute count query
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Get pagination parameters
    page = search_params.get("page", 0)
    limit = search_params.get("limit", 50)
    
    # Apply pagination directly with page
    offset = page * limit  # Calculate offset from page
    query = query.offset(offset).limit(limit)
    
    # Execute query
    result = await db.execute(query)
    users_with_roles = result.all()
    
    # Get the organization name
    org_query = select(Organization.name).where(Organization.id == org_id)
    org_result = await db.execute(org_query)
    org_name = org_result.scalar()
    
    # Format response
    users_data = [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": role.value,
            "is_email_verified": user.is_email_verified,
            "organization": {
                "id": org_id,
                "name": org_name
            }
        }
        for user, role in users_with_roles
    ]
    
    # Get pagination metadata using the standard function
    pagination = get_pagination_dict(
        total_count=total_count,
        page=page,
        limit=limit
    )
    
    # Return a clean response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Organization users retrieved successfully",
        data={
            "users": users_data,
            "pagination": pagination
        }
    )

async def get_users_for_user_admin_orgs(user_id: int, search_params: Dict[str, Any], db: DBSession):
    """Get users for organizations where the requesting user is an admin"""
    
    # First, find all organizations where the user is an admin
    admin_orgs_query = select(Organization.id).join(
        OrganizationMember,
        and_(
            OrganizationMember.org_id == Organization.id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.role == OrganizationRoleType.ADMIN
        )
    )
    admin_orgs_result = await db.execute(admin_orgs_query)
    admin_org_ids = admin_orgs_result.scalars().all()
    
    if not admin_org_ids:
        # User is not an admin of any organization
        page = search_params.get("page", 0)
        limit = search_params.get("limit", 50)
        
        # Use standard pagination function
        pagination = get_pagination_dict(
            total_count=0,
            page=page,
            limit=limit
        )
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="No organizations found where you are an admin",
            data={
                "users": [],
                "pagination": pagination
            }
        )
    
    # Build query to get users across all these organizations
    query = select(
        User,
        OrganizationMember.role,
        Organization.id.label("org_id"),
        Organization.name.label("org_name")
    ).join(
        OrganizationMember,
        OrganizationMember.user_id == User.id
    ).join(
        Organization,
        Organization.id == OrganizationMember.org_id
    ).where(
        OrganizationMember.org_id.in_(admin_org_ids)
    )
    
    # Apply filters
    role_filter = search_params.get("role")
    if role_filter:
        if isinstance(role_filter, str):
            query = query.where(OrganizationMember.role == OrganizationRoleType(role_filter))
        else:
            query = query.where(OrganizationMember.role == role_filter)
    
    email_filter = search_params.get("email")
    if email_filter:
        query = query.where(User.email.ilike(f"%{email_filter}%"))
    
    name_filter = search_params.get("name")
    if name_filter:
        query = query.where(User.name.ilike(f"%{name_filter}%"))
    
    # Count total for pagination
    count_query = select(func.count()).select_from(
        select(User.id).join(
            OrganizationMember,
            OrganizationMember.user_id == User.id
        ).where(
            OrganizationMember.org_id.in_(admin_org_ids)
        ).subquery()
    )
    
    # Apply the same filters to count query
    if role_filter:
        if isinstance(role_filter, str):
            count_query = select(func.count()).select_from(
                select(User.id).join(
                    OrganizationMember,
                    OrganizationMember.user_id == User.id
                ).where(
                    and_(
                        OrganizationMember.org_id.in_(admin_org_ids),
                        OrganizationMember.role == OrganizationRoleType(role_filter)
                    )
                ).subquery()
            )
        else:
            count_query = select(func.count()).select_from(
                select(User.id).join(
                    OrganizationMember,
                    OrganizationMember.user_id == User.id
                ).where(
                    and_(
                        OrganizationMember.org_id.in_(admin_org_ids),
                        OrganizationMember.role == role_filter
                    )
                ).subquery()
            )
    
    if email_filter:
        count_query = select(func.count()).select_from(
            select(User.id).join(
                OrganizationMember,
                OrganizationMember.user_id == User.id
            ).where(
                and_(
                    OrganizationMember.org_id.in_(admin_org_ids),
                    User.email.ilike(f"%{email_filter}%")
                )
            ).subquery()
        )
    
    if name_filter:
        count_query = select(func.count()).select_from(
            select(User.id).join(
                OrganizationMember,
                OrganizationMember.user_id == User.id
            ).where(
                and_(
                    OrganizationMember.org_id.in_(admin_org_ids),
                    User.name.ilike(f"%{name_filter}%")
                )
            ).subquery()
        )
    
    # Execute count query
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Get pagination parameters
    page = search_params.get("page", 0)
    limit = search_params.get("limit", 50)
    
    # Apply pagination directly with page
    offset = page * limit  # Calculate offset from page
    query = query.offset(offset).limit(limit)
    
    # Execute query
    result = await db.execute(query)
    users_with_data = result.all()
    
    # Format response
    users_data = [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": role.value,
            "is_email_verified": user.is_email_verified,
            "organization": {
                "id": org_id,
                "name": org_name
            }
        }
        for user, role, org_id, org_name in users_with_data
    ]
    
    # Get pagination metadata using the standard function
    pagination = get_pagination_dict(
        total_count=total_count,
        page=page,
        limit=limit
    )
    
    # Return a clean response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="Users retrieved successfully",
        data={
            "users": users_data,
            "pagination": pagination
        }
    )

async def get_all_users(search_params: Dict[str, Any], db: DBSession):
    """Get all users across all organizations (for Kitsa admins/superadmins)"""
    
    # Build query to get users with their organizations
    query = select(
        User,
        OrganizationMember.role,
        Organization.id.label("org_id"),
        Organization.name.label("org_name")
    ).outerjoin(  # Use outerjoin to include users without organization memberships
        OrganizationMember,
        OrganizationMember.user_id == User.id
    ).outerjoin(
        Organization,
        Organization.id == OrganizationMember.org_id
    )
    
    # Apply filters
    role_filter = search_params.get("role")
    if role_filter:
        if isinstance(role_filter, str):
            query = query.where(OrganizationMember.role == OrganizationRoleType(role_filter))
        else:
            query = query.where(OrganizationMember.role == role_filter)
    
    email_filter = search_params.get("email")
    if email_filter:
        query = query.where(User.email.ilike(f"%{email_filter}%"))
    
    name_filter = search_params.get("name")
    if name_filter:
        query = query.where(User.name.ilike(f"%{name_filter}%"))
    
    org_id_filter = search_params.get("org_id")
    if org_id_filter:
        query = query.where(OrganizationMember.org_id == org_id_filter)
    
    # Count total users for pagination
    count_query = select(func.count()).select_from(User)
    
    # Apply user-specific filters to count query too
    if email_filter:
        count_query = count_query.where(User.email.ilike(f"%{email_filter}%"))
    
    if name_filter:
        count_query = count_query.where(User.name.ilike(f"%{name_filter}%"))
    
    # If we have org or role filters, we need a more complex count query
    if org_id_filter or role_filter:
        filtered_user_query = select(User.id).outerjoin(
            OrganizationMember,
            OrganizationMember.user_id == User.id
        )
        
        if org_id_filter:
            filtered_user_query = filtered_user_query.where(OrganizationMember.org_id == org_id_filter)
        
        if role_filter:
            if isinstance(role_filter, str):
                filtered_user_query = filtered_user_query.where(OrganizationMember.role == OrganizationRoleType(role_filter))
            else:
                filtered_user_query = filtered_user_query.where(OrganizationMember.role == role_filter)
        
        if email_filter:
            filtered_user_query = filtered_user_query.where(User.email.ilike(f"%{email_filter}%"))
        
        if name_filter:
            filtered_user_query = filtered_user_query.where(User.name.ilike(f"%{name_filter}%"))
        
        count_query = select(func.count()).select_from(filtered_user_query.subquery())
    
    # Execute count query
    count_result = await db.execute(count_query)
    total_count = count_result.scalar()
    
    # Get pagination parameters
    page = search_params.get("page", 0)
    limit = search_params.get("limit", 50)
    
    # Apply pagination directly with page
    offset = page * limit  # Calculate offset from page
    query = query.offset(offset).limit(limit)
    
    # Execute query
    result = await db.execute(query)
    users_with_data = result.all()
    
    # Group users by user ID with their organizations
    users_map = {}
    for user, role, org_id, org_name in users_with_data:
        if user.id not in users_map:
            users_map[user.id] = {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "is_email_verified": user.is_email_verified,
                "organizations": []
            }
        
        # Only add org if the user is actually in an org
        if org_id is not None:
            users_map[user.id]["organizations"].append({
                "id": org_id,
                "name": org_name,
                "role": role.value if role else None
            })
    
    # Convert map to list
    users_data = list(users_map.values())
    
    # Get pagination metadata using the standard function
    pagination = get_pagination_dict(
        total_count=total_count,
        page=page,
        limit=limit
    )
    
    # Return a clean response
    return StandardResponse(
        status=ResponseStatus.SUCCESS,
        message="All users retrieved successfully",
        data={
            "users": users_data,
            "pagination": pagination
        }
    )