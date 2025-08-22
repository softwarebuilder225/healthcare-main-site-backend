import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi import Depends
from sqlalchemy import select, or_, and_, func, text
from collections import defaultdict
from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus, PaginationRequest
from common.utils.pagination import get_pagination_dict

# Import the models
from common.sqlalchemy_models.operations.map_layers import LayerList, GroupOrgAccess, LayerGroupList
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminFetchOrgLayers(BaseModel):
    """Fetch organization layers request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    org_id: int = Field(..., description="Organization ID to fetch layers for")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": 5,
                "pagination": {
                    "page": 0,
                    "limit": 20,
                    "sort_by": "name",
                    "sort_dir": "asc"
                },
                "filters": {
                    "org_id": 15,
                    "is_public": True
                }
            }
        }
    }




class LayerInfo(BaseModel):
    """Response model for a single layer with its organizations"""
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
    is_added: bool = False  # Indicates if this layer is added to the org


class AdminLayersListResponse(BaseModel):
    """Response model for organization layers list"""
    layers: Optional[List[LayerInfo]] = None
    layer_count: int = 0
    pagination: Dict[str, Any]






def _fetch_private_layers_query(org_id: int):
    """
    Build a SQLAlchemy query to fetch private layers with optional organization filter.
    If org_id is provided, it will only return layers that the organization has access to.
    """
    # Subquery: get all layer IDs that the org has access to through group access
    org_layer_subq = select(LayerList.id).join(
        LayerGroupList, LayerList.layer_group_id == LayerGroupList.id
    ).join(
        GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id
    ).where(GroupOrgAccess.org_id == org_id).subquery()

    # Main query: fetch all layers, and annotate is_added = True if layer is in org_layer_subq, else False
    base_query = select(
        LayerList,
        (LayerList.id.in_(select(org_layer_subq.c.layer_id))).label("is_added")
    ).where(
        LayerList.is_active.is_(True),
        LayerList.is_public.is_(False)
    )

    return base_query


async def _format_layers_response(layers, pagination_dict) -> AdminLayersListResponse:
    
    
    layers_list: List[LayerInfo] = []
    for layer,is_added in layers:
        layer_info = LayerInfo(
            id=layer.id,
            layer_id=layer.layer_id,
            name=layer.name,
            is_active=layer.is_active,
            is_public=layer.is_public,
            l1_id=layer.l1_id,
            l1_name=layer.l1_name,
            l1_v_value=layer.l1_v_value,
            l1_v_label=layer.l1_v_label,
            l2_id=layer.l2_id,
            l2_name=layer.l2_name,
            l2_v_value=layer.l2_v_value,
            l2_v_label=layer.l2_v_label,
            l3_id=layer.l3_id,
            l3_name=layer.l3_name,
            l3_v_value=layer.l3_v_value,
            l3_v_label=layer.l3_v_label,
            is_added=is_added
        )
        layers_list.append(layer_info)

    return AdminLayersListResponse(
        layers=layers_list,
        layer_count=len(layers_list),
        pagination=pagination_dict,
    )

 


async def handler(form: AdminFetchOrgLayers, db: DBSession):
    try:
        admin_user_id = form.user_id
        org_id = form.org_id
        # Check if admin has appropriate permissions using standardized function
        is_kitsa_admin_superadmin = await check_kitsa_admin_superadmin(admin_user_id, db)
        
        if not is_kitsa_admin_superadmin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to fetch layers. Kitsa admin or superadmin role required."
            )

        # Get pagination parameters
        page = form.pagination.page
        limit = form.pagination.limit
        sort_by = form.pagination.sort_by
        sort_dir = form.pagination.sort_dir
        
        
        # Build the filtered query (this contains all filter logic in one place)
        filtered_query = _fetch_private_layers_query(org_id)

        # Count total layers from the filtered query
        count_query = select(func.count(func.distinct(filtered_query.subquery().c.id)))
        count_result = await db.execute(count_query)
        total_layers = count_result.scalar() or 0
        
        # Get pagination metadata
        pagination_dict = get_pagination_dict(
            total_count=total_layers,
            page=page,
            limit=limit
        )

        # Determine sort column
        if sort_by == "name":
            sort_column = LayerList.name
        elif sort_by == "layer_id":
            sort_column = LayerList.layer_id
        elif sort_by == "is_public":
            sort_column = LayerList.is_public
        elif sort_by == "is_added":
            # Sort by access status (added first, then not added)
            sort_column = text("is_added")
        else:
            sort_column = LayerList.name  # default sort
        
        # Apply sort direction
        if sort_dir.lower() == "desc":
            sort_column = sort_column.desc()

        # Get filtered layer IDs with pagination
        paginated_query = filtered_query.order_by(sort_column).offset(page * limit).limit(limit)
        paginated_result = await db.execute(paginated_query)
        layers = paginated_result.fetchall()
        # Now get all organization access data for these specific layers

        # Format the response
        response = await _format_layers_response(layers, pagination_dict)

        # # Return clean JSON response using model_dump()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Layers retrieved successfully",
            data=response.model_dump()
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
    
    # Test with org_id filter
    request = AdminFetchOrgLayers(
        user_id=1,
        org_id=1,
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "is_public",
            "sort_dir": "asc"
        },

    )
    result = test_handler(handler, request, stage='dev')
    print(result)