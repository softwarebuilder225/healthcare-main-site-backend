import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Annotated, List, Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import get_current_user_id, get_optional_user_active_org_id

# Import handlers
from organization.create.handler_create_organization    import handler as create_org_handler        , CreateOrgForm
from organization.get.handler_get_organizations         import handler as get_orgs_handler          , GetOrganizationsForm
from organization.update.handler_update_organization    import handler as update_org_handler        , UpdateOrgForm
from organization.delete.handler_delete_organization    import handler as delete_org_handler        , DeleteOrgForm
from organization.users.handler_admin_get_user          import handler as admin_get_user_handler
from organization.users.handler_admin_update_user       import handler as admin_update_user_handler , AdminUpdateUserForm
from organization.users.handler_get_org_users           import handler as get_users_handler         , GetOrgUsersForm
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
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]

# -----------------------------------------
# Organization Management
# -----------------------------------------
@org_router.post("/make_org")
async def create_organization(
    org_data: CreateOrgForm, 
    user_id: UserID, 
    db: DBSession
):
    """Create a new organization - requires Kitsa Admin or higher"""
    org_data.user_id = user_id
    return await create_org_handler(org_data, db)

@org_router.get("/get_orgs")
async def get_organizations(
    user_id: UserID,
    db: DBSession,
    module: str = Query(..., description="Module name to get whether to return all organizations or user-specific ones"),
    org_uq_id: Optional[str] = Query(None, description="Filter by organization unique ID (partial match)"),
    name: Optional[str] = Query(None, description="Filter by organization name (partial match)"),
    org_type: Optional[str] = Query(None, description="Filter by organization type (sponsor, site, cro, smo, provider, kitsa)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(50, gt=0, le=100, description="Max number of results per page"),
    kitsa_admin: bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all orgs)"),
):
    """
    Get organizations with optional filtering - Kitsa Admin / Super admin see all, others see their own organizations

    - **user_id**: ID of the user making the request
    - **org_uq_id**: Filter by organization unique ID (partial match allowed)
    - **name**: Filter by name (partial match)
    - **org_type**: Filter by organization type (sponsor, site, cro, smo, provider, kitsa)
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return (1-100)
    - **kitsa_admin**: Whether user is coming from kitsa_admin page (can see all orgs). Default: False
    - **add_user**: Whether to add user to the organization if not already a member (default: False)

    """
    
    # Create the form object with the request parameters
    form = GetOrganizationsForm(
        user_id     = user_id,
        module      = module,
        org_uq_id   = org_uq_id,
        name        = name,
        org_type    = org_type,
        page        = page,
        limit       = limit,
        kitsa_admin = kitsa_admin
    )
    
    return await get_orgs_handler(form, db)


@org_router.put("/update_org/{org_uq_id}")
async def update_organization(
    user_id: UserID, 
    org_uq_id: str,
    org_data: UpdateOrgForm,
    db: DBSession
):
    """Update an organization - requires Admin or higher in the organization"""
    org_data.org_uq_id = org_uq_id
    org_data.user_id = user_id
    return await update_org_handler(org_data, db)


@org_router.delete("/delete_org/{org_uq_id}")
async def delete_organization(
    user_id: UserID, 
    org_uq_id: str,
    db: DBSession
):
    """Delete an organization - requires Kitsa Admin or higher"""
    org_data = DeleteOrgForm(
        user_id=user_id,
        org_uq_id=org_uq_id
    )
    return await delete_org_handler(org_data, db)

# -----------------------------------------
# Organization User Management
# -----------------------------------------
@org_router.post("/add_user/{org_uq_id}")
async def add_user_to_org(
    user_id     : UserID, 
    org_uq_id   : str,
    user_data   : AddUserToOrgForm,
    db          : DBSession
):
    """Add a user to organization - requires Admin or higher in the organization"""
    user_data.org_uq_id = org_uq_id
    user_data.user_id   = user_id
    return await add_user_handler(user_data, db)

@org_router.put("/update_user_role/{org_uq_id}/{target_user_id}")
async def update_user_role(
    user_id         : UserID, 
    org_uq_id       : str,
    target_user_id  : int,
    role_data       : UpdateUserRoleForm,
    db              : DBSession
):
    """Update a user's role in organization - requires Admin or higher in the organization"""
    role_data.user_id           = user_id
    role_data.org_uq_id         = org_uq_id
    role_data.target_user_id    = target_user_id
    return await update_role_handler(role_data, db)

@org_router.delete("/remove_user/{org_uq_id}/{target_user_id}")
async def remove_user_from_org(
    user_id         : UserID, 
    org_uq_id       : str,
    target_user_id  : int,
    db              : DBSession
):
    """Remove a user from organization - requires Admin or higher in the organization"""
    removal_data = RemoveUserFromOrgForm(
        user_id         = user_id,
        org_uq_id       = org_uq_id,
        target_user_id  = target_user_id,
    )
    return await remove_user_handler(removal_data, db)

# -----------------------------------------
# Get all users for all organizations
# -----------------------------------------
@org_router.get("/get_org_users")
async def get_organization_users(
    user_id         : UserID,
    active_org_id   : ActiveOrgId,
    db              : DBSession,
    role            : Optional[str] = Query(None, description="Filter by role (superadmin, admin, member, viewer)"),
    email           : Optional[str] = Query(None, description="Filter by email (partial match)"),
    name            : Optional[str] = Query(None, description="Filter by name (partial match)"),
    page            : int = Query(0, ge=0, description="Page number (0-based)"),
    limit           : int = Query(50, gt=0, le=100, description="Max number of results per page"),
    kitsa_admin     : bool = Query(False, description="Whether user is coming from kitsa_admin page (can see all users)")
):
    """
    Get all users across organizations with optional filtering
    - **user_id**: ID of the user making the request
    - **active_org_id**: Currently active organization ID
    
    **Access Control:**
    - **kitsa_admin=True**: Kitsa admins can see all users across all organizations (including users without organizations)
    - **kitsa_admin=False**: Regular users can see all users from organizations they are members of
    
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
   
    # Create the form object with the request parameters
    form = GetOrgUsersForm(
        user_id         = user_id,
        active_org_id   = active_org_id,
        role            = role,
        email           = email,
        name            = name,
        page            = page,
        limit           = limit,
        kitsa_admin     = kitsa_admin
    )
    
    return await get_users_handler(form, db)

# -----------------------------------------
# Admin User Management
# -----------------------------------------

@org_router.get("/get_user_profile/{target_user_id}")
async def admin_get_profile(
    user_id: UserID,
    target_user_id: int,
    db: DBSession
):
    """Get a user's profile - requires appropriate permissions"""
    return await admin_get_user_handler(target_user_id, db)

@org_router.put("/update_user_profile/{target_user_id}")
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
    user_data.user_id = user_id
    return await admin_update_user_handler(user_data, db)