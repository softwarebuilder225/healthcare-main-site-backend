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
    layer_id: int
    l3_id: Optional[str] = None
    l3_name: Optional[str] = None
    l3_v_value: Optional[str] = None
    l3_v_label: Optional[str] = None


class L2Level(BaseModel):
    """L2 level data with L3 children"""
    layer_id: Optional[int] = None
    l2_id: Optional[str] = None
    l2_name: Optional[str] = None
    l2_v_value: Optional[str] = None
    l2_v_label: Optional[str] = None
    l3_levels: Optional[List[L3Level]] = None


class L1Level(BaseModel):
    """L1 level data with L2 children"""
    layer_id: Optional[int] = None
    l1_id: Optional[str] = None
    l1_name: Optional[str] = None
    l1_v_value: Optional[str] = None
    l1_v_label: Optional[str] = None
    l2_levels: Optional[List[L2Level]] = None


class LayerInfo(BaseModel):
    """Layer information with hierarchy"""
    layer_table_name: str
    name: str
    is_public: bool
    l1_levels: Optional[List[L1Level]] = None


class LayersHierarchyResponse(BaseModel):
    """Hierarchical response for layers organized by layer first, then levels"""
    layers: List[LayerInfo] = []
    total_count: int = 0


def _build_hierarchy(layers) -> LayersHierarchyResponse:
    """
    Build hierarchical structure grouped by layer_table_name with unique L1->L2->L3 combinations.
    Structure: Layer (grouped by layer_table_name) -> L1 -> L2 -> L3
    
    Note: 
    - Uses layer_table_name for grouping layers together
    - layer_id (Layer.id) is included at the innermost level only:
      * If L3 exists: layer_id in L3Level
      * If only L2 exists: layer_id in L2Level  
      * If only L1 exists: layer_id in L1Level
    """
    
    # Group by layer_table_name (layer_id)
    layer_groups = defaultdict(list)
    for layer in layers:
        # Use layer_table_name as the primary grouping key
        layer_key = getattr(layer, 'layer_table_name', layer.id)
        layer_groups[layer_key].append(layer)
    
    layer_infos = []
    total_count = len(layers)
    
    # Process each layer group
    for layer_key, layer_records in layer_groups.items():
        # Get layer metadata from first record
        layer_meta = layer_records[0]
        
        # Group by L1 combinations (l1_id + l1_v_value)
        l1_groups = defaultdict(list)
        for record in layer_records:
            if record.l1_id is not None:
                l1_key = f"{record.l1_id}-{record.l1_v_value}"
                l1_groups[l1_key].append(record)
        
        l1_levels = []
        
        # Process each L1 group
        for l1_key, l1_records in l1_groups.items():
            l1_meta = l1_records[0]  # Get L1 metadata from first record
            
            # Get unique L2 combinations for this L1
            l2_seen = set()
            l2_records = []
            for record in l1_records:
                if record.l2_id is not None:
                    l2_key = f"{record.l2_id}-{record.l2_v_value}"
                    if l2_key not in l2_seen:
                        l2_seen.add(l2_key)
                        l2_records.append(record)
            
            l2_levels = []
            
            # Process unique L2 combinations
            for l2_record in l2_records:
                # Get unique L3 combinations for this specific L2
                l3_seen = set()
                l3_records = []
                for record in l1_records:
                    if (record.l2_id == l2_record.l2_id and 
                        record.l2_v_value == l2_record.l2_v_value and 
                        record.l3_id is not None):
                        l3_key = f"{record.l3_id}-{record.l3_v_value}"
                        if l3_key not in l3_seen:
                            l3_seen.add(l3_key)
                            l3_records.append(record)
                
                # Build L3 levels if they exist
                l3_levels = []
                if l3_records:
                    for l3_record in l3_records:
                        l3_levels.append(L3Level(
                            layer_id=l3_record.id,
                            l3_id=l3_record.l3_id,
                            l3_name=l3_record.l3_name,
                            l3_v_value=l3_record.l3_v_value,
                            l3_v_label=l3_record.l3_v_label
                        ))
                
                # Build L2 level
                l2_level = L2Level(
                    layer_id=l2_record.id if not l3_levels else None,  # Include layer_id only if no L3 levels
                    l2_id=l2_record.l2_id,
                    l2_name=l2_record.l2_name,
                    l2_v_value=l2_record.l2_v_value,
                    l2_v_label=l2_record.l2_v_label,
                    l3_levels=l3_levels if l3_levels else None
                )
                l2_levels.append(l2_level)
            
            # Build L1 level
            l1_level = L1Level(
                layer_id=l1_meta.id if not l2_levels else None,  # Include layer_id only if no L2 levels
                l1_id=l1_meta.l1_id,
                l1_name=l1_meta.l1_name,
                l1_v_value=l1_meta.l1_v_value,
                l1_v_label=l1_meta.l1_v_label,
                l2_levels=l2_levels if l2_levels else None
            )
            l1_levels.append(l1_level)
        
        # Build layer info
        layer_info = LayerInfo(
            layer_table_name=layer_key,  # Use layer_table_name for grouping
            name=layer_meta.name,
            is_public=layer_meta.is_public,
            l1_levels=l1_levels if l1_levels else None
        )
        layer_infos.append(layer_info)
    
    # Sort layers: public first, then by name
    layer_infos.sort(key=lambda x: (not x.is_public, x.name))
    
    return LayersHierarchyResponse(
        layers=layer_infos,
        total_count=total_count
    )


async def handler(form: LayersListForm, db: DBSession):
    """
    Get hierarchical list of layers based on user access permissions.
    
    If active_org_id is not specified: return all active public layers
    If active_org_id is specified: return active public layers + layers available to the organization
    
    Returns layers organized with layer_table_name as the primary grouping:
    Layer (grouped by layer_table_name) -> L1 -> L2 -> L3 (with unique combinations at each level)
    
    Each layer includes:
    - layer_table_name: The table name used for grouping layers
    - layer_id: The actual Layer.id (included at the innermost level only)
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
                GroupOrgAccess, LayerList.layer_group_id == GroupOrgAccess.layer_group_id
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
        
        # Build hierarchical structure grouped by layer_id with unique combinations
        hierarchy_response = _build_hierarchy(layers)
        
        logger.info(f"Successfully retrieved {hierarchy_response.total_count} layer records organized into {len(hierarchy_response.layers)} unique layers with hierarchical structure")
        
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