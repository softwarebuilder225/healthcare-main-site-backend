import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi import Depends
from sqlalchemy import select, or_, and_
from collections import defaultdict
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, LayerOrgAccess
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_user_permissions


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminFetchOrgLayers(BaseModel):
    """Fetch organization layers request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    active_org_id: int = Field(None, description="Active organization ID for user")
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "active_org_id": 10
            }
        }
    }


class LayerResponse(BaseModel):
    """Response model for a single layer"""
    id: int
    layer_id: str
    name: str
    is_active: bool
    is_public: bool
    l1_id: Optional[str] = None
    l1_name: Optional[str] = None
    l1_v_value: Optional[str] = None
    l1_v_label: Optional[str] = None
    l2_id: Optional[str] = None
    l2_name: Optional[str] = None
    l2_v_value: Optional[str] = None
    l2_v_label: Optional[str] = None
    l3_id: Optional[str] = None
    l3_name: Optional[str] = None
    l3_v_value: Optional[str] = None
    l3_v_label: Optional[str] = None

class OrgLayerResponse(BaseModel):
    """Response model for organization layers"""
    org_id: Optional[int] = None
    org_uq_id: Optional[str] = None
    org_name: Optional[str] = None
    org_type: Optional[str] = None
    layers: List[LayerResponse]
    total_count: Optional[int] = None


async def _get_layers_query( db: DBSession,active_org_id: Optional[int] = None,):
    # Fetch all layers with their organization access
    stmt = select(LayerList.id,
          LayerList.layer_id,
          LayerList.name,
          LayerList.is_active,
              LayerList.is_public,
              LayerList.l1_id,
              LayerList.l1_name,
              LayerList.l1_v_value,
              LayerList.l1_v_label,
              LayerList.l2_id,
              LayerList.l2_name,
              LayerList.l2_v_value,
              LayerList.l2_v_label,
              LayerList.l3_id,
              LayerList.l3_name,
              LayerList.l3_v_value,
              LayerList.l3_v_label,
              LayerOrgAccess.org_id,
              Organization.org_uq_id,
              Organization.name.label('org_name'),
              Organization.org_type).join(
            LayerOrgAccess, LayerList.id == LayerOrgAccess.layer_id, isouter=True
        ).join(
            Organization, LayerOrgAccess.org_id == Organization.id, isouter=True
        ).where(
            and_(
                LayerList.is_active == True,
                or_(
                    LayerList.is_public == True, 
                    LayerOrgAccess.org_id == active_org_id
                )
            )
        )
    result = await db.execute(stmt)
    layers = result.fetchall()
    return layers

async def _format_layers_response(layers, active_org_id: Optional[int] = None) -> List[OrgLayerResponse]:
    
    # Group layers by organization using defaultdict
    org_layers_dict = defaultdict(list)
    
    # First pass: group layers by org_id
    for layer in layers:
        org_layers_dict[layer.org_id].append(layer)
    
    # Second pass: create OrgLayerResponse objects
    org_layers: Dict[int, OrgLayerResponse] = {}
    for org_id, org_layer_list in org_layers_dict.items():
        first_layer = org_layer_list[0]  # Get org info from first layer
        
        layer_responses = [
            layer if isinstance(layer, LayerResponse) else LayerResponse(**layer._asdict())
            for layer in org_layer_list
        ]
        
        org_layers[org_id] = OrgLayerResponse(
            org_id=org_id,
            org_uq_id=first_layer.org_uq_id,
            org_name=first_layer.org_name,
            org_type=first_layer.org_type,
            layers=layer_responses,
            total_count=len(layer_responses)
        )
    # Convert to list for response
    org_layers_list = list(org_layers.values())
    return org_layers_list


async def handler(form: AdminFetchOrgLayers, db: DBSession):
    try:
        admin_user_id   = form.user_id
        active_org_id   = form.active_org_id
        # Check if admin has appropriate permissions using standardized function
        _, is_kitsa_admin, is_kitsa_superadmin = await check_kitsa_user_permissions(admin_user_id, 1, db, False)

        if not is_kitsa_admin and not is_kitsa_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to fetch organization's layers. Kitsa admin or superadmin role required."
            )

        # Fetch layers with organization access
        layers = await _get_layers_query(db, active_org_id)

        if not layers:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No layers found for the specified organization.",
                data=None
            )
        # Format the response
        org_layers_list = await _format_layers_response(layers, active_org_id)

        # Return clean JSON response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Layers retrieved successfully",
            data=org_layers_list
        )
        
    except Exception as e:
        logger.error(f"Error getting layers list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving layers: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    request = AdminFetchOrgLayers(user_id=123, active_org_id=1)
    result = test_handler(handler, request, stage='dev')
    print(result)