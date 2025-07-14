import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import Depends
from sqlalchemy import select, or_, and_

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, LayerOrgAccess
from common.sqlalchemy_models.user.org import OrganizationMember

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class LayersListForm(BaseModel):
    """Request model for retrieving a list of layers"""
    user_id: Optional[int] = Field(None, description="User ID for organization-specific layer access")
    active_org_id: Optional[int] = Field(None, description="Active organization ID for user, if any")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 123,
                "active_org_id": 456,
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


async def handler(form: LayersListForm, db: DBSession):
    """
    Get list of layers based on user access permissions.
    
    If user_id is not specified: return all active public layers
    If user_id is specified: return active public layers + active layers 
    accessible via user's single active organization
    """
    try:
        logger.info(f"Getting layers list for user_id: {form.user_id}")
        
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
            # User with org - use JOIN for better performance
            query = select(LayerList).outerjoin(
                LayerOrgAccess, LayerList.id == LayerOrgAccess.layer_id
            ).where(
                and_(
                    LayerList.is_active == True,
                    or_(
                        LayerList.is_public == True,
                        LayerOrgAccess.org_id == form.active_org_id
                    )
                )
            ).distinct()
            logger.info(f"Returning public + organization-accessible layers for org {form.active_org_id}")
        
        # Execute query
        result = await db.execute(query.order_by(LayerList.name))
        layers = result.scalars().all()
        
        # Transform results to response format
        layer_responses = []
        for layer in layers:
            # Convert SQLAlchemy model directly to a dictionary
            layer_data = {
                "id": layer.id,
                "layer_id": layer.layer_id,
                "name": layer.name,
                "is_active": layer.is_active,
                "is_public": layer.is_public,
                "l1_id": layer.l1_id,
                "l1_name": layer.l1_name,
                "l1_v_value": layer.l1_v_value,
                "l1_v_label": layer.l1_v_label,
                "l2_id": layer.l2_id,
                "l2_name": layer.l2_name,
                "l2_v_value": layer.l2_v_value,
                "l2_v_label": layer.l2_v_label,
                "l3_id": layer.l3_id,
                "l3_name": layer.l3_name,
                "l3_v_value": layer.l3_v_value,
                "l3_v_label": layer.l3_v_label,
            }
            layer_responses.append(layer_data)
        
        logger.info(f"Successfully retrieved {len(layer_responses)} layers")
        
        # Return clean JSON response
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Layers retrieved successfully",
            data={
                "layers": layer_responses,
                "total_count": len(layer_responses)
            }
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
    
    request = LayersListForm(user_id=123)
    result = test_handler(handler, request, stage='dev')
    print(result)