from typing import List, Optional
from fastapi import APIRouter, Query, Path

from common.db.dependencies     import DBSession
from common.auth.dependencies   import CurrentUserContext

# Import handlers
from kitsa_admin.layers.access.handler_org_layer_access           import handler as handler_org_layer_access, AdminUpdateOrgLayerAccess
from kitsa_admin.layers.access.handler_layer_org_access           import handler as handler_layer_org_access, AdminUpdateLayerOrgAccess
from kitsa_admin.layers.list.handler_layer_group_list_group_centric    import handler as handler_layer_group_list_group_centric, AdminFetchOrgGroups as LayerGroupCentricRequest
from kitsa_admin.layers.list.handler_layer_group_list_org_centric      import handler as handler_layer_group_list_org_centric, AdminFetchOrgGroupLayers as OrgCentricRequest
from kitsa_admin.layers.list.handler_layer_group_list_single_org       import handler as handler_layer_group_list_single_org, AdminFetchOrgLayerGroups as SingleOrgRequest


# Create router for layers management
manage_layers_router = APIRouter()


@manage_layers_router.get("/list_group_centric", summary="View all layer groups with their organizations")
async def admin_list_layer_groups_centric(
    user_context: CurrentUserContext,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, group_id)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id_list: Optional[List[int]] = Query(None, description="Filter by organization ID - shows only layer groups this org has access to"),
    group_id: Optional[int] = Query(None, description="Filter by specific layer group ID")
):
    """
    View all layer groups in the system with their associated organizations - requires Kitsa Admin or higher
    
    **Layer Group-Centric View**: Returns layer groups as the primary entities, each with a list of organizations that have access to it.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns layer groups with their organization access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, group_id) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id_list**: Filter by organization ID - shows only layer groups this org has access to
    - **group_id**: Filter by specific layer group ID - Optional
    
    **Returns:**
    ```json
    {
      "groups": [
        {
          "id": 1,
          "group_name": "Group A",
          "organizations": [
            {"org_id": 1, "org_name": "Org 1"},
            {"org_id": 2, "org_name": "Org 2"}
          ],
          "organization_count": 2
        }
      ]
    }
    ```
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Construct the filters object (only include non-None values)
    filters = {}
    if org_id_list is not None:
        filters["org_id_list"] = org_id_list
    if group_id is not None:
        filters["group_id"] = group_id
    
    # Create the form object
    form = LayerGroupCentricRequest(
        user_id=user_context["user_id"],
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the layer-centric handler
    return await handler_layer_group_list_group_centric(form, db)


@manage_layers_router.get("/list_org_centric", summary="View all organizations with their layer groups (admin only)")
async def admin_list_orgs_centric(
    user_context: CurrentUserContext,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id_list: Optional[List[int]] = Query(None, description="Filter by organization ID - shows only layer groups this org has access to"),
    group_id: Optional[int] = Query(None, description="Filter by specific layer group ID")
):
    """
    View all organizations in the system with their accessible layer groups - requires Kitsa Admin or higher
    
    **Organization-Centric View**: Returns organizations as the primary entities, each with a list of layer groups they have access to.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns organizations with their layer group access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, group_id) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id_list**: Filter by organization ID - shows only layer groups this org has access to
    - **group_id**: Filter by specific layer group ID - Optional
    
    **Returns:**
    ```json
    {
      "orgs": [
        {
          "org_id": 1,
          "org_name": "Org 1",
          "layer_groups": [
            {"id": 1, "group_name": "Group A", "name": "Group A"},
            {"id": 2, "group_name": "Group B", "name": "Group B"}
          ],
          "layer_group_count": 2
        }
      ]
    }
    ```
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Construct the filters object (only include non-None values)
    filters = {}
    if org_id_list is not None:
        filters["org_id_list"] = org_id_list
    if group_id is not None:
        filters["group_id"] = group_id
    
    # Create the form object
    form = OrgCentricRequest(
        user_id=user_context["user_id"],
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the org-centric handler
    return await handler_layer_group_list_org_centric(form, db)


@manage_layers_router.post("/access_org_centric", summary="Update Organization Layer Access")
async def update_org_layer_access(
    user_context: CurrentUserContext,
    form: AdminUpdateOrgLayerAccess,
    db: DBSession
):
    """
    Create access for an organization to multiple layers.
    
    Requires Kitsa admin or superadmin permissions.

    target_org_id: Organization ID to grant access to
    target_layer_ids: List of layer IDs to grant access to (minimum 1 required)

    The system will:
    - Skip public layers (no access needed)
    - Skip layers that already have access
    - Only create access for private layers that don't have access yet
    - Validate that all layer IDs exist in the system
    - Will delete existing access for layers not in the target list

    Returns detailed information about which layers were processed in each category.
    """
    form.user_id = user_context["user_id"]
    return await handler_org_layer_access(form, db)

@manage_layers_router.post("/access_layer_centric",summary="Update Layer Access for Multiple Organizations")
async def update_layer_org_access(
    user_context: CurrentUserContext,
    form: AdminUpdateLayerOrgAccess,
    db: DBSession
):
    """
     Update organization access for a specific layer - requires Kitsa Admin or higher
    
    - **target_layer_id**: Single layer ID to update access for (required)
    - **target_org_ids**: List of organization IDs that should have access to this layer (minimum 1 required)
    
    The system will synchronize access by:
    - Creating access for organizations in target_org_ids that don't have access
    - Removing access for organizations not in target_org_ids that currently have access
    - Validating that the layer and all organization IDs exist in the system
    
    Returns detailed information about which organizations were processed in each category.
    """
    form.user_id = user_context["user_id"]
    return await handler_layer_org_access(form, db)

@manage_layers_router.get("/get_org_layers/{org_id}", summary="Get all private layer groups for specific organization (admin only)")
async def admin_get_org_layers(
    user_context: CurrentUserContext,
    db: DBSession,
    org_id: int = Path(..., description="Organization ID to get layers for"),
    # Pagination parameters
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)")
):
    """
    Get all private layer groups with access status for a specific organization - requires Kitsa Admin or higher
    
    **Single Organization View**: Returns all private layer groups with `is_added` flag indicating if the organization has access.
    This is designed for the organization management UI where you want to see/update which layer groups an organization can access.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns only private layer groups (public layer groups don't need access management)
    
    **Parameters:**
    - **org_id**: Organization ID to check layer access for (required)
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, layer_id, is_public) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    
    **Returns:**
    ```json
    {
      "layer_groups": [
        {
          "id": 1,
          "group_name": "Group A",
          "name": "Group A",
          "is_added": true
        },
        {
          "id": 2,
          "group_name": "Group B",
          "name": "Group B",
          "is_added": false
        }
      ],
      "layer_group_count": 2
    }
    ```
    
    **Use Case:**
    Perfect for organization management UI where you click on an organization and want to see all private layer groups 
    with checkboxes indicating which ones the org currently has access to.
    """
    # Construct the pagination object
    pagination = {
        "page": page,
        "limit": limit,
        "sort_by": sort_by,
        "sort_dir": sort_dir
    }
    
    # Create the form object
    form = SingleOrgRequest(
        user_id=user_context["user_id"],
        org_id=org_id,
        pagination=pagination
    )
    
    # Call the single org handler
    return await handler_layer_group_list_single_org(form, db)
