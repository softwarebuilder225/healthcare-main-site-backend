import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query, Form, UploadFile, File, Request
from typing import Annotated, List, Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import (
    CurrentUserContext, OrgAdminContext, OrgMemberContext, OrgViewerContext, OrgContext
)

# Import handlers
from organization.get.handler_get_org import handler as get_org_handler

# Import UPDATE handlers - Contact, Location, Q&A, Profile
from organization.update.info.handler_update_org_data_contact       import handler as update_org_contact_handler, UpdateOrgContactForm
from organization.update.info.handler_update_org_profile_id         import handler as update_org_profile_id_handler, UpdateOrgProfileForm
from organization.update.location.handler_update_org_data_location  import handler as update_org_location_handler, UpdateOrgLocationForm
from organization.update.qa.handler_update_org_data_update_qa       import handler as update_org_qa_handler, UpdateOrgQAForm

# Import PHOTO handlers - Upload, List, Delete
from organization.update.photos.handler_update_org_data_photos_upload   import handler as upload_org_photo_handler, OrgPhotoUploadForm, parse_org_photo_upload_form
from organization.update.photos.handler_update_org_data_photo_list      import handler as list_org_photos_handler, OrgPhotosListRequest
from organization.update.photos.handler_update_org_data_photos_delete   import handler as delete_org_photo_handler, delete_all_org_photos_handler, OrgPhotoDeleteRequest, OrgPhotosDeleteAllRequest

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
# Organization Profile ID
# -----------------------------------------
@org_router.put("/update_profile")
async def update_organization_profile(
    user_context: OrgAdminContext,  # Requires org admin permissions
    profile_data: UpdateOrgProfileForm,
    db: DBSession
):
    """Update organization profile_id (URL slug) - requires Admin or higher"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    profile_data.user_id = user_id
    profile_data.org_id = active_org_id
    return await update_org_profile_id_handler(profile_data, db)


# -----------------------------------------
# Organization Contact Information
# -----------------------------------------
@org_router.put("/update_contact")
async def update_organization_contact(
    user_context: OrgAdminContext,  # Requires org admin permissions
    contact_data: UpdateOrgContactForm,
    db: DBSession
):
    """Update organization contact information - requires Admin or higher"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    contact_data.user_id = user_id
    contact_data.org_id = active_org_id
    return await update_org_contact_handler(contact_data, db)


# -----------------------------------------
# Organization Location Management
# -----------------------------------------
@org_router.put("/update_location")
async def update_organization_location(
    user_context: OrgAdminContext,  # Requires org admin permissions
    location_data: UpdateOrgLocationForm,
    db: DBSession
):
    """Update organization location and coordinates - requires Admin or higher"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    location_data.user_id = user_id
    location_data.org_id = active_org_id
    return await update_org_location_handler(location_data, db)


# -----------------------------------------
# Organization Q&A Management
# -----------------------------------------
@org_router.put("/update_qa")
async def update_organization_qa(
    user_context: OrgAdminContext,  # Requires org admin permissions
    qa_data: UpdateOrgQAForm,
    db: DBSession
):
    """Update organization Q&A information - requires Admin or higher"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]
    
    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    qa_data.user_id = user_id
    qa_data.org_id = active_org_id
    return await update_org_qa_handler(qa_data, db)


# -----------------------------------------
# Organization Photo Management
# -----------------------------------------
@org_router.post("/upload_photos")
async def upload_organization_photos(
    user_context: OrgAdminContext,  # Requires org admin permissions
    request: Request,
    db: DBSession
):
    """Upload multiple photos for the organization - requires Admin or higher"""
    user_id = user_context["user_id"]
    active_org_id = user_context["active_org_id"]

    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    # Parse the multipart form data
    photo_data = await parse_org_photo_upload_form(request)
    photo_data.org_id = active_org_id
    
    return await upload_org_photo_handler(photo_data, db)


@org_router.get("/list_photos")
async def list_organization_photos(
    user_context: OrgMemberContext,  # Requires org membership
    db: DBSession
):
    """List all photos for the organization - requires membership"""
    active_org_id = user_context["active_org_id"]

    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    list_request = OrgPhotosListRequest(org_id=active_org_id)
    return await list_org_photos_handler(list_request, db)


@org_router.delete("/delete_photo/{photo_id}")
async def delete_organization_photo(
    user_context: OrgAdminContext,  # Requires org admin permissions
    photo_id: int,
    db: DBSession
):
    """Delete a specific organization photo - requires Admin or higher"""
    active_org_id = user_context["active_org_id"]

    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    delete_request = OrgPhotoDeleteRequest(
        org_id=active_org_id,
        photo_id=photo_id
    )
    return await delete_org_photo_handler(delete_request, db)


@org_router.delete("/delete_all_photos")
async def delete_all_organization_photos(
    user_context: OrgAdminContext,  # Requires org admin permissions
    db: DBSession
):
    """Delete all organization photos - requires Admin or higher"""
    active_org_id = user_context["active_org_id"]

    if active_org_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization found. Please set an active organization first."
        )
    
    delete_all_request = OrgPhotosDeleteAllRequest(org_id=active_org_id)
    return await delete_all_org_photos_handler(delete_all_request, db)


# -----------------------------------------
# Organization User Management
# -----------------------------------------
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

