from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies     import DBSession
from common.auth.dependencies   import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type
from common.models.api_models   import StandardResponse, ResponseStatus
from common.cache.redis_dependencies import RedisSession


from layers.list.handler_layers_list               import handler as handler_layers_list, LayersListForm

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
