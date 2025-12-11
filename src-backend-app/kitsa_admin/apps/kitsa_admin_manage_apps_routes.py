from typing import List, Optional
from fastapi import APIRouter, Query, Depends

from common.db.dependencies     import DBSession
from common.auth.dependencies   import KitsaAdminContext, KitsaViewerContext
from common.models.api_models   import StandardResponse

# Import handlers
from kitsa_admin.apps.app_list.handler_manage_apps_list           import handler as list_apps_handler, ListAppsForm
from kitsa_admin.apps.app_list.handler_manage_apps_add            import handler as add_app_handler, AddAppForm
from kitsa_admin.apps.app_list.handler_manage_apps_delete         import handler as delete_app_handler, DeleteAppForm
from kitsa_admin.apps.org_app_access.handler_org_app_access_list  import handler as list_org_app_access_handler, ListOrgAppAccessForm
from kitsa_admin.apps.org_app_access.handler_org_app_access_update import handler as update_org_app_access_handler, AdminUpdateOrgAppAccess


# Create router for app management
manage_apps_router = APIRouter()


# -----------------------------------------
# App Management
# -----------------------------------------

@manage_apps_router.get("/apps/list", summary="List Apps")
async def list_apps(
    user_context: KitsaViewerContext,  # Read access for manage routes
    db: DBSession,
    name: Optional[str] = Query(None, description="Filter by name (partial match)"),
    description: Optional[str] = Query(None, description="Filter by description (partial match)"),
    category: Optional[List[str]] = Query(None, description="Filter by categories (finds records containing any of these categories)"),
    type: Optional[List[str]] = Query(None, description="Filter by types (finds records containing any of these types)"),
    vendor: Optional[str] = Query(None, description="Filter by vendor (partial match)"),
    is_featured: Optional[bool] = Query(None, description="Filter by featured status"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    is_verified: Optional[bool] = Query(None, description="Filter by verified status"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, created_at, vendor, etc.)"),
    sort_dir: str = Query("asc", description="Sort direction (asc/desc)")
):
    """
    Get a paginated list of apps with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results per page (1-100)
    - **sort_by**: Sort by field (name, created_at, vendor, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **name**: Filter by name (partial match)
    - **description**: Filter by description (partial match)
    - **category**: Filter by categories (array overlap)
    - **type**: Filter by types (array overlap)
    - **vendor**: Filter by vendor (partial match)
    - **is_featured**: Filter by featured status
    - **is_active**: Filter by active status
    - **is_verified**: Filter by verified status
    """
    
    # Create the form object with the request parameters
    form = ListAppsForm(
        name=name,
        description=description,
        category=category,
        type=type,
        vendor=vendor,
        is_featured=is_featured,
        is_active=is_active,
        is_verified=is_verified,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_apps_handler(form, db)


@manage_apps_router.post("/apps/add", summary="Add App")
async def add_app(
    app_data: AddAppForm,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Create a new app in the system.
    
    - **app_data**: The app form data containing all app information
    """
    return await add_app_handler(app_data, db)


@manage_apps_router.delete("/apps/delete/{app_id}", summary="Delete App")
async def delete_app(
    app_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Delete an app from the system.
    
    - **app_id**: ID of the app to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteAppForm(app_id=app_id)
    
    return await delete_app_handler(form, db)


# -----------------------------------------
# Organization App Access Management
# -----------------------------------------

@manage_apps_router.get("/apps/org-access/list", summary="List Organization App Access")
async def list_org_app_access(
    user_context: KitsaViewerContext,  # Read access for manage routes
    db: DBSession,
    app_id: Optional[int] = Query(None, description="Filter by app ID"),
    app_uq_name_id: Optional[str] = Query(None, description="Filter by app unique identifier"),
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    access_level: Optional[str] = Query(None, description="Filter by access level"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags (finds records containing any of these tags)"),
    notes: Optional[str] = Query(None, description="Filter by notes (partial match)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Max number of results per page"),
    sort_by: str = Query("org_name", description="Sort by field (org_name, app_name, access_level, etc.)"),
    sort_dir: str = Query("asc", description="Sort direction (asc/desc)")
):
    """
    Get a paginated list of organization app access records with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results per page (1-100)
    - **sort_by**: Sort by field (org_name, app_name, access_level, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **app_id**: Filter by app ID
    - **app_uq_name_id**: Filter by app unique identifier
    - **org_id**: Filter by organization ID
    - **is_active**: Filter by active status
    - **access_level**: Filter by access level (basic, premium, enterprise)
    - **tags**: Filter by tags (finds records containing any of these tags)
    - **notes**: Filter by notes (partial match)
    """
    
    # Create the form object with the request parameters
    form = ListOrgAppAccessForm(
        app_id=app_id,
        app_uq_name_id=app_uq_name_id,
        org_id=org_id,
        is_active=is_active,
        access_level=access_level,
        tags=tags,
        notes=notes,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_org_app_access_handler(form, db)


@manage_apps_router.post("/apps/org-access/update", summary="Update Organization App Access")
async def update_org_app_access(
    access_data: AdminUpdateOrgAppAccess,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
):
    """
    Update app access for an organization with detailed per-app configurations.
    
    This endpoint synchronizes the organization's app access by:
    - Creating access for apps in target_apps that don't have access
    - Updating access for apps in target_apps that already have access
    - Removing access for apps not in target_apps that currently have access
    - Validating that the organization and all app IDs exist in the system
    
    Each app in target_apps can have individual configurations for:
    - is_active: Whether the app access is active
    - access_level: Access level (basic, premium, enterprise, etc.)
    - subscription_start/end: Individual subscription periods
    - tags: App-specific access tags
    - notes: App-specific access notes
    - additional_config: Custom configuration per app
    - usage_metrics: Usage tracking per app
    
    - **access_data**: Form containing organization ID and list of app configurations
    """
    access_data.user_id = user_context["user_id"]
    return await update_org_app_access_handler(access_data, db)



