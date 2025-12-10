from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from typing import Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import OrgAdminContext, OrgMemberContext, OrgViewerContext, CurrentUserContext, OptionalUserContext
from common.security import with_rate_limit

# Import GET handlers
from organization.get.handler_get_org import handler as get_org_handler

# Import DETAIL handlers
from organization.detail.handler_org_detail_info            import handler as handler_org_detail, OrgDetailRequest
from organization.detail.handler_org_detail_qa              import handler as handler_org_detail_qa, OrgDataDisplayRequest
from organization.detail.handler_org_detail_team_members    import handler as handler_org_detail_team_members, OrgMembersDetailForm
from organization.detail.handler_org_simplified_detail      import handler as handler_org_simplified_detail, OrgSimplifiedDetailRequest
from organization.detail.handler_org_profile_id             import handler as handler_org_profile_id, OrgProfileIdRequest
from organization.detail.handler_org_sites_list             import handler as handler_org_sites_list, OrgSitesListRequest
from organization.detail.handler_org_photos_list            import handler as handler_list_org_photos, OrgPhotosListRequest

# Import USER management handlers
from organization.users.handler_get_user            import handler as get_user_handler, GetUserForm
from organization.users.handler_update_user         import handler as update_user_handler, UpdateUserForm
from organization.users.handler_get_org_users       import handler as get_users_handler, GetOrgUsersForm
from organization.users.handler_manage_org_users    import handler_add_user as add_user_handler, AddUserToOrgForm, handler_update_user_role as update_role_handler, UpdateUserRoleForm, handler_remove_user as remove_user_handler, RemoveUserFromOrgForm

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
# Organization Detail Routes
# -----------------------------------------
@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/info", summary="Get Detailed Organization Information")
async def org_detail_info(
    user_context: OptionalUserContext,
    db: DBSession,
    profile_id: str = Path(..., description="Profile ID of the Organization to retrieve details for")
):
    """
    Get comprehensive information about a specific organization including contact info,
    location, media, and other details.
    
    - **profile_id**: The Profile ID of the organization to retrieve detailed information for
    """
    request = OrgDetailRequest(profile_id=profile_id)
    return await handler_org_detail(request, db)


@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/simplified", summary="Get Simplified Organization Information")
async def org_simplified_detail(
    user_context: OptionalUserContext,
    db: DBSession,
    profile_id: str = Path(..., description="Profile ID of the Organization to retrieve")
):
    """
    Get simplified organization information including basic details and contact info.
    
    - **profile_id**: The Profile ID of the organization to retrieve
    """
    request = OrgSimplifiedDetailRequest(profile_id=profile_id)
    return await handler_org_simplified_detail(request, db)


@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/team_members", summary="Get Team members of the Organization")
async def org_detail_team_members(
    db: DBSession,
    profile_id: str,
    user_context: OptionalUserContext,
):
    """
    Get all the team members of the given Organization

    - **profile_id**: The Profile ID of the organization to retrieve all the team members for
    """
    request = OrgMembersDetailForm(
        profile_id=profile_id,
        user_id=user_context["user_id"] if user_context else None
    )
    return await handler_org_detail_team_members(request, db)


@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/qa", summary="Get Organization Question/Answer Data")
async def org_detail_qa(
    user_context: OptionalUserContext,
    db: DBSession,
    profile_id: str = Path(..., description="Profile ID of the Organization to retrieve Q&A data for")
):
    """
    Get question and answer data for a specific organization in a simple key-value format.
    
    This endpoint retrieves organization data from the OrgDataAnswerRegistry, prioritizing values from
    different sources (override > public > ai) and returning them as a simple
    dictionary of question_name: value pairs.
    
    - **profile_id**: The Profile ID of the organization to retrieve Q&A data for
    
    Returns:
    ```json
    {
        "groups": {
            "Group Name": {
                "question_id": "value"
            }
        }
    }
    ```
    
    Note: Standard values are returned as labels (human-readable) instead of value codes.
    """
    request = OrgDataDisplayRequest(profile_id=profile_id)
    return await handler_org_detail_qa(request, db)


@with_rate_limit(requests=60, window=60)  # 60 requests per minute
@org_router.get("/profile_id/{org_id}", summary="Get Organization Profile ID")
async def get_org_profile_id(
    user_context: CurrentUserContext,
    db: DBSession,
    org_id: int
):
    """
    Get the profile_id and org_uq_id for an organization by its org_id.
    
    - **org_id**: The organization ID to get the profile_id for
    """
    request = OrgProfileIdRequest(org_id=org_id)
    return await handler_org_profile_id(request, db)


@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/photos", summary="List organization photos")
async def list_organization_photos(
    user_context: OptionalUserContext,
    profile_id: str,
    db: DBSession
):
    """
    List all photos for an organization by profile_id.
    
    **Parameters:**
    - **profile_id**: Organization profile_id (URL slug)

    **Returns:**
    List of all organization photos with URLs and metadata
    """
    list_request = OrgPhotosListRequest(profile_id=profile_id)
    return await handler_list_org_photos(list_request, db)


@with_rate_limit(requests=30, window=60)  # 30 requests per minute
@org_router.get("/detail/{profile_id}/sites", summary="Get Paginated List of Organization Sites")
async def org_sites_list(
    db: DBSession,
    user_context: OptionalUserContext,
    profile_id: str = Path(..., description="Profile ID of the Organization"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page"),
    sort_by: str = Query("name", description="Field to sort by"),
    sort_dir: str = Query("asc", description="Sort direction (asc or desc)")
):
    """
    Get a paginated list of all sites that the organization can manage.
    
    This endpoint returns simplified site card information for display including:
    - Basic site information (profile_id, kitsa_id, verification status, etc.)
    - Locations
    - Media/photos
    - Key trial statistics (recruiting count, total trials, sponsors, conditions)
    - Organization-specific tags and notes
    
    **Pagination:**
    - **page**: Page number (0-based indexing)
    - **limit**: Number of sites per page (1-100)
    
    **Sorting:**
    - **sort_by**: Field to sort by (name, profile_completion, etc.)
    - **sort_dir**: Sort direction (asc or desc)
    
    **Returns:**
    Paginated list of sites with card display details
    """
    request = OrgSitesListRequest(
        profile_id=profile_id,
        page=page,
        limit=limit,
        sort_by=sort_by,
        sort_dir=sort_dir
    )
    return await handler_org_sites_list(request, db)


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

