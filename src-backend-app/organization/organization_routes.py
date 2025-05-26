import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Annotated, List, Optional
from pydantic import BaseModel

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id

# Import handlers
from organization.create.handler_create_organization    import handler as create_org_handler        , CreateOrgForm
from organization.get.handler_get_organizations         import handler as get_orgs_handler          , GetOrganizationsForm
from organization.update.handler_update_organization    import handler as update_org_handler        , UpdateOrgForm
from organization.users.handler_admin_update_user       import handler as admin_update_user_handler , AdminUpdateUserForm
from organization.users.handler_get_org_users           import handler as get_users_handler
from organization.users.handler_manage_org_users        import (
            handler_add_user            as add_user_handler     , AddUserToOrgForm,
            handler_update_user_role    as update_role_handler  , UpdateUserRoleForm,
            handler_remove_user         as remove_user_handler  , RemoveUserFromOrgForm
)

logger = logging.getLogger(__name__)

# Create router
org_router = APIRouter()

# Create a type alias for the user_id dependency
UserID = Annotated[int, Depends(get_current_user_id)]

# -----------------------------------------
# Organization Management
# -----------------------------------------
@org_router.post("make_org")
async def create_organization(
    org_data: CreateOrgForm, 
    user_id: UserID, 
    db: DBSession
):
    """Create a new organization - requires Kitsa Admin or higher"""
    org_data.user_id = user_id
    return await create_org_handler(org_data, db)

@org_router.get("get_all_orgs")
async def get_organizations(
    user_id: UserID, 
    db: DBSession,
    name: Optional[str] = None,
    org_type: Optional[str] = None,
    limit: int = 50,
    page: int = 0  # Changed from offset to page
):
    """
    Get all organizations with optional filtering
    
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type
    - **limit**: Max number of results to return
    - **page**: Page number (0-based)
    """
    
    # Create the form object with the request parameters
    form = GetOrganizationsForm(
        user_id=user_id,
        name=name,
        org_type=org_type,
        limit=limit,
        page=page  # Changed from offset to page
    )
    
    return await get_orgs_handler(form, db)

@org_router.get("/{org_id}")
async def get_organization(
    org_id: int,
    user_id: UserID, 
    db: DBSession
):
    """Get a specific organization by ID"""
    
    # Create the form object with the specific org_id
    form = GetOrganizationsForm(
        user_id=user_id,
        org_id=org_id
    )
    
    return await get_orgs_handler(form, db)

@org_router.put("/{org_id}")
async def update_organization(
    org_id: int,
    org_data: UpdateOrgForm,
    user_id: UserID, 
    db: DBSession
):
    """Update an organization - requires Admin or higher in the organization"""
    org_data.org_id = org_id
    org_data.updated_by_user_id = user_id
    return await update_org_handler(org_data, db)

# -----------------------------------------
# Organization User Management
# -----------------------------------------
@org_router.post("/{org_id}/users")
async def add_user_to_org(
    org_id: int,
    user_data: AddUserToOrgForm,
    user_id: UserID, 
    db: DBSession
):
    """Add a user to organization - requires Admin or higher in the organization"""
    user_data.org_id = org_id
    user_data.added_by_user_id = user_id
    return await add_user_handler(user_data, db)

@org_router.put("/{org_id}/users/{target_user_id}")
async def update_user_role(
    org_id: int,
    target_user_id: int,
    role_data: UpdateUserRoleForm,
    user_id: UserID, 
    db: DBSession
):
    """Update a user's role in organization - requires Admin or higher in the organization"""
    role_data.org_id = org_id
    role_data.target_user_id = target_user_id
    role_data.updated_by_user_id = user_id
    return await update_role_handler(role_data, db)

@org_router.delete("/{org_id}/users/{target_user_id}")
async def remove_user_from_org(
    org_id: int,
    target_user_id: int,
    user_id: UserID, 
    db: DBSession
):
    """Remove a user from organization - requires Admin or higher in the organization"""
    removal_data = RemoveUserFromOrgForm(
        org_id=org_id,
        target_user_id=target_user_id,
        removed_by_user_id=user_id
    )
    return await remove_user_handler(removal_data, db)

# -----------------------------------------
# Get all users for all organizations
# -----------------------------------------
@org_router.get("/users")
async def get_all_users(
    user_id: UserID,
    db: DBSession,
    org_id: Optional[int] = None,
    role: Optional[str] = None,
    email: Optional[str] = None,
    name: Optional[str] = None,
    limit: int = 50,
    page: int = 0  # Already using page
):
    """
    Get all users across organizations with optional filtering
    - Kitsa admin or higher required for all users
    - Organization admins can see users in their organization
    
    - **org_id**: Filter by organization ID
    - **role**: Filter by role (admin, member, viewer, superadmin)
    - **email**: Filter by email (partial match)
    - **name**: Filter by name (partial match)
    - **limit**: Max number of results to return
    - **page**: Page number (0-based)
    """
   
    search_params = {
        "org_id": org_id,
        "role": role,
        "email": email,
        "name": name,
        "limit": limit,
        "page": page,  # Pass page directly instead of converting to offset
        "user_id": user_id  # Current user making the request
    }
    return await get_users_handler(search_params, db)

# -----------------------------------------
# Admin User Management
# -----------------------------------------
@org_router.put("/users/{target_user_id}")
async def admin_update_user(
    target_user_id: int,
    user_data: AdminUpdateUserForm,
    user_id: UserID,
    db: DBSession
):
    """
    Admin update of a user's profile - requires Kitsa Admin or higher
    Only superadmins can update superadmin profiles
    """
    user_data.target_user_id = target_user_id
    user_data.updated_by_user_id = user_id
    return await admin_update_user_handler(user_data, db)