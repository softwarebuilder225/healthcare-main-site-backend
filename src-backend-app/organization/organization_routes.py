from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from typing import Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import OrgAdminContext, OrgMemberContext, OrgViewerContext, CurrentUserContext, OptionalUserContext
from common.security import with_rate_limit

# Import GET handlers
from organization.get.handler_get_org import handler as get_org_handler

# Import USER management handlers
from organization.users.handler_get_user            import handler as get_user_handler, GetUserForm
from organization.users.handler_update_user         import handler as update_user_handler, UpdateUserForm
from organization.users.handler_get_org_users       import handler as get_users_handler, GetOrgUsersForm
from organization.users.handler_manage_org_users    import handler_add_user as add_user_handler, AddUserToOrgForm, handler_update_user_role as update_role_handler, UpdateUserRoleForm, handler_remove_user as remove_user_handler, RemoveUserFromOrgForm

# Import APP ACCESS handlers
from organization.app_access.handler_update_app_access import handler as update_app_access_handler, UpdateOrgAppAccessForm

# Create router
org_router = APIRouter()

# -----------------------------------------
# Organization Information
# -----------------------------------------
@with_rate_limit(requests=100, window=60)  # 100 requests per minute for org members
@org_router.get("/get_org_info/{org_id}")
async def get_organization_info(
    user_context: OrgMemberContext,  # Requires org membership
    org_id: int,
    db: DBSession
):
    """Get organization information including associated sites and apps - requires org membership"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    return await get_org_handler(org_id, db)



# -----------------------------------------
# Organization User Management
# -----------------------------------------
@with_rate_limit(requests=20, window=60)  # 20 user additions per minute
@org_router.post("/add_user")
async def add_user_to_org(
    user_context: OrgAdminContext,  # Requires org admin permissions
    user_data: AddUserToOrgForm,
    db: DBSession
):
    """Add a user to the current active organization - requires Admin or higher in the organization"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    user_data.org_id = active_org_id
    user_data.user_id = user_id
    return await add_user_handler(user_data, db)

@with_rate_limit(requests=20, window=60)  # 20 role updates per minute
@org_router.put("/update_user_role/{target_user_id}")
async def update_user_role(
    user_context: OrgAdminContext,  # Requires org admin permissions
    target_user_id: int,
    role_data: UpdateUserRoleForm,
    db: DBSession
):
    """Update a user's role in the current active organization - requires Admin or higher in the organization"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    role_data.user_id           = user_id
    role_data.org_id            = active_org_id
    role_data.target_user_id    = target_user_id
    return await update_role_handler(role_data, db)

@with_rate_limit(requests=20, window=60)  # 20 user removals per minute
@org_router.delete("/remove_user/{target_user_id}")
async def remove_user_from_org(
    user_context: OrgAdminContext,  # Requires org admin permissions
    target_user_id: int,
    db: DBSession
):
    """Remove a user from the current active organization - requires Admin or higher in the organization"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    removal_data = RemoveUserFromOrgForm(
        user_id         = user_id,
        org_id          = active_org_id,
        target_user_id  = target_user_id,
    )
    return await remove_user_handler(removal_data, db)

@with_rate_limit(requests=100, window=60)  # 100 requests per minute
@org_router.get("/get_org_users")
async def get_organization_users(
    user_context: OrgViewerContext,  # Requires org membership to view users
    db: DBSession,
    role            : Optional[str] = Query(None, description="Filter by role (superadmin, admin, member, viewer)"),
    email           : Optional[str] = Query(None, description="Filter by email (partial match)"),
    name            : Optional[str] = Query(None, description="Filter by name (partial match)"),
    page            : int = Query(0, ge=0, description="Page number (0-based)"),
    limit           : int = Query(50, gt=0, le=100, description="Max number of results per page")
):
    """
    Get all users across organizations with optional filtering
    - **user_context**: Authentication context with user and org info
    
    **Parameters:**
    - **role**: Filter by role (superadmin, admin, member, viewer) - Optional
    - **email**: Filter by email (partial match) - Optional
    - **name**: Filter by name (partial match) - Optional
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 50
    - **kitsa_admin**: Whether user is coming from kitsa_admin page - Default: False
    
    **Returns:**
    Users grouped by organization with pagination metadata
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
   
    # Create the form object with the request parameters
    form = GetOrgUsersForm(
        user_id         = user_id,
        active_org_id   = active_org_id,
        role            = role,
        email           = email,
        name            = name,
        page            = page,
        limit           = limit
    )
    
    return await get_users_handler(form, db)

@org_router.get("/get_user_profile/{target_user_id}")
async def admin_get_profile(
    user_context: OrgMemberContext,  # Requires org membership
    target_user_id: int,
    db: DBSession
):
    """Get a user's profile - requires user to be in the current active organization"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    # Create the form object
    form = GetUserForm(
        user_id=user_id,
        target_user_id=target_user_id,
        org_id=active_org_id
    )
    
    return await get_user_handler(form, db)

@org_router.put("/update_user_profile/{target_user_id}")
async def admin_update_user(
    user_context: OrgAdminContext,  # Requires org admin permissions
    target_user_id: int,
    user_data: UpdateUserForm,
    db: DBSession
):
    """
    Admin update of a user's profile - requires user to be in the current active organization
    Only admins can update user profiles within their organization
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    user_data.target_user_id = target_user_id
    user_data.user_id = user_id
    user_data.org_id = active_org_id
    return await update_user_handler(user_data, db)


# -----------------------------------------
# Organization App Access
# -----------------------------------------
@with_rate_limit(requests=20, window=60)  # 20 updates per minute
@org_router.post("/app_access/update")
async def update_org_app_access(
    user_context: OrgAdminContext,  # Requires org admin permissions
    access_data: UpdateOrgAppAccessForm,
    db: DBSession,
):
    """Add apps to the current active organization's accessible app list.

    This is an additive/merge endpoint:
    - Creates new OrgAppAccess rows for app IDs not already accessible.
    - Does not delete existing org app accesses.
    """
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]

    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first.",
        )

    access_data.user_id = user_id
    access_data.target_org_id = active_org_id
    return await update_app_access_handler(access_data, db)

