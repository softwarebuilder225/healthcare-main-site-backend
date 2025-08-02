from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies             import DBSession
from common.auth.dependencies           import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type
from common.models.api_models           import StandardResponse, ResponseStatus
from common.cache.redis_dependencies    import RedisSession


from layers.map.handler_layers_list_user              import handler as handler_layers_list_user, LayersListForm
from layers.access.handler_layer_access               import handler as handler_layer_access,AdminUpdateAccess
from layers.map.handler_layers_map                    import handler as handler_layers_map
from layers.list.handler_layers_list_layer_centric    import handler as handler_layers_list_layer_centric, AdminFetchOrgLayers as LayerCentricRequest
from layers.list.handler_layers_list_org_centric      import handler as handler_layers_list_org_centric, AdminFetchOrgLayers as OrgCentricRequest
from layers.list.handler_layers_list_single_org       import handler as handler_layers_list_single_org, AdminFetchOrgLayers as SingleOrgRequest


# Create router with prefix and tag
layer_router = APIRouter()

UserID          = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


#-------------------------------
# APIs called from the Map
#-------------------------------
@layer_router.get("/map/list", summary="Get Available Map Layers")
async def get_layers_list(
    active_org_id : ActiveOrgId,
    db: DBSession
):
    """
    Get list of available map layers based on user access permissions.
    
    If active_org_id is None: returns only public active layers
    If active_org_id is not None: returns public active layers + organization-accessible layers

    Returns all three levels (l1, l2, l3) with id, name, v_value, and v_label for each level.
    """
    # Create the request form
    form = LayersListForm(org_id=active_org_id)
    # Call the handler
    return await handler_layers_list_user(form, db)


@layer_router.get("/map/{layer_id}.pbf", summary="Get Vector Tile for Layer Data")
async def get_layer_map_tile(
    db: DBSession,
    redis: RedisSession,
    layer_id: str = Path(..., description="Layer table name/identifier"),
    l1_id: Optional[str] = Query(None, description="L1 column name for filtering"),
    l1_v_value: Optional[str] = Query(None, description="L1 filter value"),
    l2_id: Optional[str] = Query(None, description="L2 column name for filtering"),
    l2_v_value: Optional[str] = Query(None, description="L2 filter value"),
    l3_id: Optional[str] = Query(None, description="L3 column name for filtering"),
    l3_v_value: Optional[str] = Query(None, description="L3 filter value")
):
    """
    Get a vector tile for the requested layer and map coordinates.
    
    This endpoint generates Mapbox Vector Tiles (MVT) for custom map layers with optional filtering.
    Access is controlled by organization permissions - users can only access layers their organization has access to.
    
    **Path Parameters:**
    - **layer_id**: The identifier of the layer table to query
    
    **Query Parameters (Optional Filters):**
    - **l1_id/l1_v_value**: Level 1 column name and filter value (e.g., "claim_year" = "2024")
    - **l2_id/l2_v_value**: Level 2 column name and filter value (e.g., "icd10_code" = "C180") 
    - **l3_id/l3_v_value**: Level 3 column name and filter value
    
    **Example Usage:**
    - `/layers/map/us_county_disease_claims_icd10_layer.pbf`
    - `/layers/map/us_county_disease_claims_icd10_layer.pbf?l1_id=claim_year&l1_v_value=2024&l2_id=icd10_code&l2_v_value=C180`
    
    **Returns:**
    Vector tile data in Protocol Buffer format (.pbf) that can be consumed by mapping libraries like Mapbox GL JS or Leaflet.
    """
    # Build the payload for the handler
    payload = {
        "layer_id": layer_id
    }
    
    # Add optional filter parameters if provided
    if l1_id and l1_v_value is not None:
        payload["l1_id"] = l1_id
        payload["l1_v_value"] = l1_v_value
    if l2_id and l2_v_value is not None:
        payload["l2_id"] = l2_id
        payload["l2_v_value"] = l2_v_value
    if l3_id and l3_v_value is not None:
        payload["l3_id"] = l3_id
        payload["l3_v_value"] = l3_v_value
    
    # Call the handler
    return await handler_layers_map(payload, db, redis)


#---------------------------------------------------------
# APIs called from the Kitsa Management - Manage Layers
#---------------------------------------------------------

@layer_router.get("/admin/list_layers", summary="View all layers with their organizations (admin only)")
async def admin_list_layers_centric(
    user_id: UserID,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id: Optional[int] = Query(None, description="Filter by organization ID - shows only layers this org has access to"),
    is_public: Optional[bool] = Query(None, description="Filter by public/private status"),
    layer_id: Optional[str] = Query(None, description="Filter by specific layer ID")
):
    """
    View all layers in the system with their associated organizations - requires Kitsa Admin or higher
    
    **Layer-Centric View**: Returns layers as the primary entities, each with a list of organizations that have access to it.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns layers with their organization access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, layer_id, is_public) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id**: Filter by organization ID - shows only layers this org has access to
    - **is_public**: Filter by public/private status - Optional
    - **layer_id**: Filter by specific layer ID - Optional
    
    **Returns:**
    ```json
    {
      "layers": [
        {
          "id": 1,
          "layer_id": "layer_a",
          "name": "Layer A",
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
    if org_id is not None:
        filters["org_id"] = org_id
    if is_public is not None:
        filters["is_public"] = is_public
    if layer_id is not None:
        filters["layer_id"] = layer_id
    
    # Create the form object
    form = LayerCentricRequest(
        user_id=user_id,
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the layer-centric handler
    return await handler_layers_list_layer_centric(form, db)


@layer_router.get("/admin/list_orgs", summary="View all organizations with their layers (admin only)")
async def admin_list_orgs_centric(
    user_id: UserID,
    db: DBSession,
    # Pagination parameters (broken down individually)
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)"),
    # Filter parameters (broken down individually)
    org_id: Optional[int] = Query(None, description="Filter by organization ID - shows only layers this org has access to"),
    is_public: Optional[bool] = Query(None, description="Filter by public/private status"),
    layer_id: Optional[str] = Query(None, description="Filter by specific layer ID")
):
    """
    View all organizations in the system with their accessible layers - requires Kitsa Admin or higher
    
    **Organization-Centric View**: Returns organizations as the primary entities, each with a list of layers they have access to.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns organizations with their layer access information
    
    **Parameters:**
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, layer_id, is_public) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    - **org_id**: Filter by organization ID - shows only layers this org has access to
    - **is_public**: Filter by public/private status - Optional
    - **layer_id**: Filter by specific layer ID - Optional
    
    **Returns:**
    ```json
    {
      "orgs": [
        {
          "org_id": 1,
          "org_name": "Org 1",
          "layers": [
            {"id": 1, "layer_id": "layer_a", "name": "Layer A"},
            {"id": 2, "layer_id": "layer_b", "name": "Layer B"}
          ],
          "layer_count": 2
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
    if org_id is not None:
        filters["org_id"] = org_id
    if is_public is not None:
        filters["is_public"] = is_public
    if layer_id is not None:
        filters["layer_id"] = layer_id
    
    # Create the form object
    form = OrgCentricRequest(
        user_id=user_id,
        pagination=pagination,
        filters=filters if filters else None
    )
    
    # Call the org-centric handler
    return await handler_layers_list_org_centric(form, db)


@layer_router.post("/admin/access", summary="Update Organization Layer Access")
async def update_org_layer_access(
    form: AdminUpdateAccess,
    db: DBSession
):
    """
    Create access for an organization to multiple layers.
    
    Requires Kitsa admin or superadmin permissions.
    
    - **target_org_id**: Organization ID to grant access to
    - **target_layer_ids**: List of layer IDs to grant access to (minimum 1 required)
    
    The system will:
    - Skip public layers (no access needed)
    - Skip layers that already have access
    - Only create access for private layers that don't have access yet
    - Validate that all layer IDs exist in the system
    - Will delete existing access for layers not in the target list
    
    Returns detailed information about which layers were processed in each category.
    """
    return await handler_layer_access(form, db)


@layer_router.get("/admin/get_org_layers/{org_id}", summary="Get all private layers for specific organization (admin only)")
async def admin_get_org_layers(
    user_id: UserID,
    db: DBSession,
    org_id: int = Path(..., description="Organization ID to get layers for"),
    # Pagination parameters
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, gt=0, le=100, description="Max number of results per page"),
    sort_by: str = Query("name", description="Sort by field (name, layer_id, is_public)"),
    sort_dir: str = Query("asc", description="Sort direction (asc, desc)")
):
    """
    Get all private layers with access status for a specific organization - requires Kitsa Admin or higher
    
    **Single Organization View**: Returns all private layers with `is_added` flag indicating if the organization has access.
    This is designed for the organization management UI where you want to see/update which layers an organization can access.
    
    **Access Control:**
    - Requires Kitsa admin or superadmin permissions
    - Returns only private layers (public layers don't need access management)
    
    **Parameters:**
    - **org_id**: Organization ID to check layer access for (required)
    - **page**: Page number (0-based) - Default: 0
    - **limit**: Max number of results per page (1-100) - Default: 20
    - **sort_by**: Sort by field (name, layer_id, is_public) - Default: name
    - **sort_dir**: Sort direction (asc, desc) - Default: asc
    
    **Returns:**
    ```json
    {
      "layers": [
        {
          "id": 1,
          "layer_id": "layer_a",
          "name": "Layer A",
          "is_public": false,
          "is_added": true
        },
        {
          "id": 2,
          "layer_id": "layer_b", 
          "name": "Layer B",
          "is_public": false,
          "is_added": false
        }
      ],
      "layer_count": 2
    }
    ```
    
    **Use Case:**
    Perfect for organization management UI where you click on an organization and want to see all private layers 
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
        user_id=user_id,
        org_id=org_id,
        pagination=pagination
    )
    
    # Call the single org handler
    return await handler_layers_list_single_org(form, db)