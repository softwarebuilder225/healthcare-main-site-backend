from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type
from common.models.api_models   import StandardResponse, ResponseStatus
from common.cache.redis_dependencies import RedisSession


from layers.list.handler_layers_list               import handler as handler_layers_list, LayersListForm
from layers.org_access.create.handler_create_layer_access import handler as handler_create_layer_access,AdminCreateAccess
from layers.org_access.update.handler_update_layer_access import AdminUpdateAccess, handler as handler_update_layer_access
from layers.org_access.delete.handler_delete_layer_access import handler as handler_delete_layer_access, AdminDeleteAccess
from layers.org_access.handler_org_layer_list       import handler as handler_org_layer_list


# Create router with prefix and tag
layer_router = APIRouter()

UserID          = Annotated[int, Depends(get_optional_user_id)]
ActiveOrgId     = Annotated[Optional[int], Depends(get_optional_user_active_org_id)]
UserRole        = Annotated[Optional[str], Depends(get_optional_user_active_org_role)]
ActiveOrgType   = Annotated[Optional[str], Depends(get_optional_user_active_org_type)]


# Layers List Route
@layer_router.get("/list", summary="Get Available Map Layers")
async def get_layers_list(
    user_id                 : UserID,
    active_org_id           : ActiveOrgId,
    db: DBSession
):
    """
    Get list of available map layers based on user access permissions.
    
    If user is not authenticated: returns only public active layers
    If user is authenticated: returns public active layers + organization-accessible layers
    
    Returns all three levels (l1, l2, l3) with id, name, v_value, and v_label for each level.
    """
    # Create the request form
    form = LayersListForm(user_id=user_id, 
                          active_org_id=active_org_id)
    # Call the handler
    return await handler_layers_list(form, db)


@layer_router.get("/admin/all-layers", summary="View all layers in system (admin only)")
async def admin_list_all_layers(db: DBSession):
    """View all layers in the system."""
    return await handler_org_layer_list(db)

@layer_router.post("/org-access/create", summary="Create Organization Layer Access")
async def create_org_layer_access(
    form: AdminCreateAccess,
    db: DBSession
):
    """
    Create access for an organization to a specific layer.
    
    Requires admin permissions.
    """
    return await handler_create_layer_access(form, db)

@layer_router.post("/org-access/update", summary="Update Organization Layer Access")
async def update_org_layer_access(
    form: AdminUpdateAccess,
    db: DBSession
):
    """
    Update access for an organization to multiple layers.
    
    Allows adding and removing access to layers.
    Requires admin permissions.
    """
    return await handler_update_layer_access(form, db)

@layer_router.get("/org-access/delete", summary="Delete Organization Layer Access")
async def delete_org_layer_access(
    form: AdminDeleteAccess,
    db: DBSession
):
    """
    Delete access for an organization to a specific layer.
    
    Requires admin permissions.
    """
    return await handler_delete_layer_access(form, db)
