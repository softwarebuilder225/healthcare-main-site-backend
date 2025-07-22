from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies             import DBSession
from common.auth.dependencies           import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type
from common.models.api_models           import StandardResponse, ResponseStatus
from common.cache.redis_dependencies    import RedisSession


from layers.list.handler_layers_list_user             import handler as handler_layers_list_user, LayersListForm
from layers.list.handler_layers_list_admin            import handler as handler_layers_list_admin
from layers.access.create.handler_create_layer_access import handler as handler_create_layer_access,AdminCreateAccess
from layers.access.delete.handler_delete_layer_access import handler as handler_delete_layer_access, AdminDeleteAccess


# Create router with prefix and tag
layer_router = APIRouter()

UserID          = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


# Layers List Route
@layer_router.get("/list", summary="Get Available Map Layers")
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


@layer_router.get("/admin/list", summary="View all layers in system (admin only)")
async def admin_list_all_layers(db: DBSession):
    """View all layers in the system."""
    return await handler_layers_list_admin(db)


@layer_router.post("/admin/create", summary="Create Organization Layer Access")
async def create_org_layer_access(
    form: AdminCreateAccess,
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
    
    Returns detailed information about which layers were processed in each category.
    """
    return await handler_create_layer_access(form, db)


@layer_router.post("/admin/delete", summary="Delete Organization Layer Access")
async def delete_org_layer_access(
    form: AdminDeleteAccess,
    db: DBSession
):
    """
    Delete access for an organization to multiple layers.
    
    Requires Kitsa admin or superadmin permissions.
    
    - **target_org_id**: Organization ID to remove access from
    - **target_layer_ids**: List of layer IDs to remove access from (minimum 1 required)
    
    The system will:
    - Remove access for layers that currently have access
    - Skip layers that don't have access (desired state already achieved)
    - Return detailed information about which layers were deleted vs not found
    
    Returns detailed information about which layers were processed in each category.
    """
    return await handler_delete_layer_access(form, db)
