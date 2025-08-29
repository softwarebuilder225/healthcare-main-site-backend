import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, or_, and_, desc
from collections import defaultdict

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, GroupOrgAccess, LayerGroupList
from common.sqlalchemy_models.user.org import OrganizationMember

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class LayersListForm(BaseModel):
    """Request model for retrieving a list of layers"""
    active_org_id: Optional[int] = Field(None, description="Active organization ID for user, if any")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "active_org_id": 456,
            }
        }
    }


class L3Level(BaseModel):
    """L3 level data"""
    l3_id: Optional[str] = None
    l3_name: Optional[str] = None
    l3_v_value: Optional[str] = None
    l3_v_label: Optional[str] = None


class L2Level(BaseModel):
    """L2 level data with L3 children"""
    l2_id: Optional[str] = None
    l2_name: Optional[str] = None
    l2_v_value: Optional[str] = None
    l2_v_label: Optional[str] = None
    l3_levels: Optional[List[L3Level]] = None


class L1Level(BaseModel):
    """L1 level data with L2 children"""
    l1_id: Optional[str] = None
    l1_name: Optional[str] = None
    l1_v_value: Optional[str] = None
    l1_v_label: Optional[str] = None
    l2_levels: Optional[List[L2Level]] = None


class LayerInfo(BaseModel):
    """Layer information with hierarchy"""
    layer_id: str
    name: str
    is_public: bool
    l1_levels: Optional[List[L1Level]] = None


class LayersHierarchyResponse(BaseModel):
    """Hierarchical response for layers organized by layer first, then levels"""
    layers: List[LayerInfo] = []
    total_count: int = 0


def _build_hierarchy(layers) -> LayersHierarchyResponse:
    """Build hierarchical structure with layers as the primary grouping"""
    
    # Use regular dict with proper nesting - fix the defaultdict issue
    layer_groups = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(dict))))
    total_layers = 0
    
    # Group by: layer_id -> is_public -> l1 -> l2 -> l3
    for layer in layers:
        layer_key = layer.id
        is_public_key = layer.is_public
        
        # Store complete layer info at the layer level
        layer_groups[layer_key][is_public_key]["_layer_meta"] = {
            "layer_id": layer.layer_table_name,
            "name": layer.name,
            "is_public": layer.is_public
        }
        
        # Only create hierarchy if l1_id exists
        if layer.l1_id is not None:
            l1_key = layer.l1_id
            
            # Store L1 metadata
            layer_groups[layer_key][is_public_key][l1_key]["_l1_meta"] = {
                "l1_id": layer.l1_id,
                "l1_name": layer.l1_name,
                "l1_v_value": layer.l1_v_value,
                "l1_v_label": layer.l1_v_label
            }
            
            # Only create L2 level if l2_id exists
            if layer.l2_id is not None:
                l2_key = layer.l2_id
                
                # Store L2 metadata
                layer_groups[layer_key][is_public_key][l1_key][l2_key]["_l2_meta"] = {
                    "l2_id": layer.l2_id,
                    "l2_name": layer.l2_name,
                    "l2_v_value": layer.l2_v_value,
                    "l2_v_label": layer.l2_v_label
                }
                
                # Only create L3 level if l3_id exists
                if layer.l3_id is not None:
                    l3_key = layer.l3_id
                    
                    layer_groups[layer_key][is_public_key][l1_key][l2_key][l3_key] = {
                        "l3_id": layer.l3_id,
                        "l3_name": layer.l3_name,
                        "l3_v_value": layer.l3_v_value,
                        "l3_v_label": layer.l3_v_label
                    }
        
        total_layers += 1
    
    # Convert to structured response
    layer_infos = []
    
    for layer_key, layer_data in sorted(layer_groups.items()):
        for is_public_key, public_data in sorted(layer_data.items(), key=lambda x: not x[0]):  # Public first
            layer_meta = public_data.get("_layer_meta", {})
            l1_levels = []
            
            for l1_key, l1_data in sorted(public_data.items()):
                if l1_key == "_layer_meta":
                    continue
                    
                l1_meta = l1_data.get("_l1_meta", {})
                l2_levels = []
                
                for l2_key, l2_data in sorted(l1_data.items()):
                    if l2_key == "_l1_meta":
                        continue
                        
                    l2_meta = l2_data.get("_l2_meta", {})
                    l3_levels = []
                    
                    for l3_key, l3_data in sorted(l2_data.items()):
                        if l3_key == "_l2_meta":
                            continue
                            
                        l3_levels.append(L3Level(
                            l3_id=l3_data.get("l3_id"),
                            l3_name=l3_data.get("l3_name"),
                            l3_v_value=l3_data.get("l3_v_value"),
                            l3_v_label=l3_data.get("l3_v_label")
                        ))
                    
                    # Only include l3_levels if not empty
                    l2_level = L2Level(
                        l2_id=l2_meta.get("l2_id"),
                        l2_name=l2_meta.get("l2_name"),
                        l2_v_value=l2_meta.get("l2_v_value"),
                        l2_v_label=l2_meta.get("l2_v_label"),
                        l3_levels=l3_levels if l3_levels else None
                    )
                    l2_levels.append(l2_level)
                
                # Only include l2_levels if not empty
                l1_level = L1Level(
                    l1_id=l1_meta.get("l1_id"),
                    l1_name=l1_meta.get("l1_name"),
                    l1_v_value=l1_meta.get("l1_v_value"),
                    l1_v_label=l1_meta.get("l1_v_label"),
                    l2_levels=l2_levels if l2_levels else None
                )
                l1_levels.append(l1_level)
            
            # Only include l1_levels if not empty
            layer_info = LayerInfo(
                layer_id=layer_meta.get("layer_id", ""),
                name=layer_meta.get("name", ""),
                is_public=layer_meta.get("is_public", False),
                l1_levels=l1_levels if l1_levels else None
            )
            layer_infos.append(layer_info)
    
    return LayersHierarchyResponse(
        layers=layer_infos,
        total_count=total_layers
    )


async def handler(form: LayersListForm, db: DBSession):
    """
    Get hierarchical list of layers based on user access permissions.
    
    If active_org_id is not specified: return all active public layers
    If active_org_id is specified: return active public layers + layers available to the organization
    
    Returns layers organized with layer_id as the primary grouping:
    Layer -> L1 -> L2 -> L3
    """
    try:
        
        if form.active_org_id is None:
            # No organization - return only public active layers
            query = select(LayerList).where(
                and_(
                    LayerList.is_active == True,
                    LayerList.is_public == True
                )
            )
            logger.info("Returning public layers only")
        else:
            # User with org - use JOIN for better performance through layer groups
            query = select(LayerList).outerjoin(
                LayerGroupList, LayerList.layer_group_id == LayerGroupList.id
            ).outerjoin(
                GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id
            ).where(
                and_(
                    LayerList.is_active == True,
                    or_(
                        LayerList.is_public == True,
                        GroupOrgAccess.org_id == form.active_org_id
                    )
                )
            ).distinct()
            logger.info(f"Returning public + organization-accessible layers for org {form.active_org_id}")
        
        # Execute query with sorting: public layers first (desc), then by name (asc)
        result = await db.execute(
            query.order_by(desc(LayerList.is_public), LayerList.name)
        )
        layers = result.scalars().all()
        
        # Build hierarchical structure
        hierarchy_response = _build_hierarchy(layers)
        
        logger.info(f"Successfully retrieved {hierarchy_response.total_count} layers in hierarchical structure")
        
        # Return clean JSON response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Layers hierarchy retrieved successfully",
            data=hierarchy_response.model_dump(exclude_none=True)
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
    
    request = LayersListForm(active_org_id=7)
    result = test_handler(handler, request, stage='dev')
    print(result)