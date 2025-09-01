from fastapi import APIRouter, Path, Query, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional, Annotated
import json


from common.db.dependencies             import DBSession
from common.auth.dependencies           import get_optional_user_id, get_optional_user_active_org_id, get_optional_user_active_org_role, get_optional_user_active_org_type
from common.models.api_models           import StandardResponse, ResponseStatus
from common.cache.redis_dependencies    import RedisSession


from layers.map.handler_layers_list_user              import handler as handler_layers_list_user, LayersListForm
from layers.map.handler_layers_map                    import handler as handler_layers_map, LayerMapRequest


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
    form = LayersListForm(active_org_id=active_org_id)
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
    # Create LayerMapRequest object directly
    request = LayerMapRequest(
        layer_id=layer_id,
        l1_id=l1_id,
        l1_v_value=l1_v_value,
        l2_id=l2_id,
        l2_v_value=l2_v_value,
        l3_id=l3_id,
        l3_v_value=l3_v_value
    )
    
    # Call the handler with the request object
    return await handler_layers_map(request, db, redis)