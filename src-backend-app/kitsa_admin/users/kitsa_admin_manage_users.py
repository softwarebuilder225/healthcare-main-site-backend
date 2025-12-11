from typing import Optional
from fastapi import APIRouter, Query

from common.db.dependencies     import DBSession
from common.auth.dependencies   import (
    CurrentUserContext,
    KitsaAdminContext, KitsaViewerContext
)

# User handlers
from kitsa_admin.users.get.handler_get_org_users                   import handler as get_org_users_handler, GetOrgUsersForm
from kitsa_admin.users.get.handler_get_user                        import handler as get_user_handler
from kitsa_admin.users.get.handler_check_user_email                import handler as check_user_email_handler, CheckUserEmailForm

from kitsa_admin.users.write.handler_manage_org_users              import (
    handler_add_user            as add_user_handler,
    AddUserToOrgForm,
    handler_update_user_role    as update_role_handler,
    UpdateUserRoleForm,
    handler_remove_user         as remove_org_user_handler,
    RemoveUserFromOrgForm
)
from kitsa_admin.users.write.handler_update_user                   import handler as update_user_handler, UpdateUserForm
from kitsa_admin.users.write.handler_remove_user                   import handler as remove_user_handler, RemoveUserForm


# Create router for user management
manage_users_router = APIRouter()


# -----------------------------------------
# User Management Routes
# -----------------------------------------
@manage_users_router.get("/get_org_users", summary="Get Organization Users")
async def get_organization_users(
    user_context: KitsaViewerContext,  # ✅ Allow all Kitsa users to view
    db: DBSession,
    org_id: Optional[int] = Query(None, description="Filter by specific organization ID. Use 0 for users with no organization."),
    org_uq_id: Optional[str] = Query(None, description="Filter by specific organization unique string ID."),
    role: Optional[str] = Query(None, description="Filter by role (superadmin, admin, member, viewer)"),
    email: Optional[str] = Query(None, description="Filter by email (partial match)"),
    name: Optional[str] = Query(None, description="Filter by name (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
):
    """
    Get all users across organizations - Requires Kitsa organization membership (viewer+)
    ✅ Read access for all Kitsa users, write access restricted to admins
    """
    form = GetOrgUsersForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        org_uq_id=org_uq_id,
        role=role,
        email=email,
        name=name,
        page=page,
        limit=limit
    )
    
    return await get_org_users_handler(form, db)


@manage_users_router.post("/add_user/{org_id}")
async def add_user_to_org(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_id: int,
    user_data: AddUserToOrgForm,
    db: DBSession
):
    """Add a user to organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    user_data.org_id = org_id
    user_data.user_id = user_context["user_id"]
    return await add_user_handler(user_data, db)


@manage_users_router.put("/update_user_role/{org_id}/{target_user_id}")
async def update_user_role(
    user_context: KitsaAdminContext,  # Kitsa admin only
    org_id: int,
    target_user_id: int,
    role_data: UpdateUserRoleForm,
    db: DBSession
):
    """Update a user's role in organization - REQUIRES KITSA ADMIN PRIVILEGES"""
    role_data.user_id = user_context["user_id"]
    role_data.org_id = org_id
    role_data.target_user_id = target_user_id
    return await update_role_handler(role_data, db)


@manage_users_router.delete("/remove_org_user/{org_id}/{target_user_id}")
async def remove_user_from_org(
    user_context: KitsaAdminContext,  # ✅ VAPT FIX: Require Kitsa admin
    org_id: int,
    target_user_id: int,
    db: DBSession
):
    """Remove a user from organization - REQUIRES KITSA ADMIN PRIVILEGES
    ✅ VAPT FIX: Enforces Kitsa admin/superadmin authorization
    """
    removal_data = RemoveUserFromOrgForm(
        user_id=user_context["user_id"],
        org_id=org_id,
        target_user_id=target_user_id,
    )
    return await remove_org_user_handler(removal_data, db)


@manage_users_router.get("/get_user_profile/{target_user_id}")
async def admin_get_profile(
    user_context: KitsaAdminContext,  # ✅ VAPT FIX: Require Kitsa admin
    target_user_id: int,
    db: DBSession
):
    """Get a user's profile - REQUIRES KITSA ADMIN PRIVILEGES
    ✅ VAPT FIX: Enforces Kitsa admin/superadmin authorization
    """
    return await get_user_handler(target_user_id, db)


@manage_users_router.put("/update_user_profile/{target_user_id}")
async def admin_update_user(
    target_user_id: int,
    user_data: UpdateUserForm,
    user_context: KitsaAdminContext,  # ✅ VAPT FIX: Require Kitsa admin
    db: DBSession
):
    """
    Admin update of a user's profile - REQUIRES KITSA ADMIN PRIVILEGES
    ✅ VAPT FIX: Enforces Kitsa admin/superadmin authorization
    SECURITY: Only Kitsa superadmins can update their own profiles
    """
    user_data.target_user_id = target_user_id
    user_data.user_id = user_context["user_id"]
    return await update_user_handler(user_data, db)


@manage_users_router.delete("/remove_user/{target_user_id}")
async def admin_remove_user(
    target_user_id: int,
    user_context: KitsaAdminContext,  # ✅ VAPT FIX: Require Kitsa admin
    db: DBSession
):
    """
    Admin removal of a user from the system - REQUIRES KITSA ADMIN PRIVILEGES
    ✅ VAPT FIX: Enforces Kitsa admin/superadmin authorization
    SECURITY: Only Kitsa admins can remove users, superadmins can only remove themselves
    """
    remove_data = RemoveUserForm(
        target_user_id=target_user_id,
        user_id=user_context["user_id"],
    )
    return await remove_user_handler(remove_data, db)


@manage_users_router.post("/check_user_email", summary="Check if User Email Exists")
async def check_user_email(
    email_data: CheckUserEmailForm,
    user_context: CurrentUserContext,  # Require authentication
    db: DBSession
):
    """
    Check if a user email exists in the system.
    Returns user information if found, otherwise indicates user doesn't exist.
    
    - **email**: Email address to check (required)
    """
    return await check_user_email_handler(email_data, db)
