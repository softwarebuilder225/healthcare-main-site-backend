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
from common.sqlalchemy_models.operations.map_layers import LayerGroupList, GroupOrgAccess
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminFetchOrgLayerGroups(BaseModel):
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
                    "org_id": 15
                }
            }
        }
    }




class LayerGroupInfo(BaseModel):
    """Response model for a single layer with its organizations"""
    id: int
    layer_group_name: str
    is_added: bool


class AdminLayerGroupsListResponse(BaseModel):
    """Response model for organization layers list"""
    layer_groups: Optional[List[LayerGroupInfo]] = None
    layer_group_count: int = 0
    pagination: Dict[str, Any]






def _fetch_layer_groups_query(org_id: int):
    """
    Build a SQLAlchemy query to fetch layer groups with optional organization filter.
    If org_id is provided, it will only return layer groups that the organization has access to.
    """
    # Subquery: get all layer IDs that the org has access to through group access
    org_layer_group_subq = select(LayerGroupList.id).join(
        GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id
    ).where(GroupOrgAccess.org_id == org_id).subquery()

    # Main query: fetch all layer groups, and annotate is_added = True if layer group is in org_layer_group_subq, else False
    base_query = select(
        LayerGroupList,
        (LayerGroupList.id.in_(select(org_layer_group_subq.c.id))).label("is_added")
    )

    return base_query


async def _format_layer_groups_response(layer_groups, pagination_dict) -> AdminLayerGroupsListResponse:
    
    
    layer_groups_list: List[LayerGroupInfo] = []
    for layer_group,is_added in layer_groups:
        layer_group_info = LayerGroupInfo(
            id=layer_group.id,
            layer_group_name=layer_group.layer_group_name,
            is_added=is_added
        )
        layer_groups_list.append(layer_group_info)

    return AdminLayerGroupsListResponse(
        layer_groups=layer_groups_list,
        layer_group_count=len(layer_groups_list),
        pagination=pagination_dict,
    )

 


async def handler(form: AdminFetchOrgLayerGroups, db: DBSession):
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
        filtered_query = _fetch_layer_groups_query(org_id)

        # Count total layers from the filtered query
        count_query = select(func.count(func.distinct(filtered_query.subquery().c.id)))
        count_result = await db.execute(count_query)
        total_layer_groups = count_result.scalar() or 0
        
        # Get pagination metadata
        pagination_dict = get_pagination_dict(
            total_count=total_layer_groups,
            page=page,
            limit=limit
        )

        # Determine sort column
        if sort_by == "name":
            sort_column = LayerGroupList.layer_group_name
        elif sort_by == "group_id":
            sort_column = LayerGroupList.id
        elif sort_by == "is_added":
            # Sort by access status (added first, then not added)
            sort_column = text("is_added")
        else:
            sort_column = LayerGroupList.layer_group_name  # default sort
        
        # Apply sort direction
        if sort_dir.lower() == "desc":
            sort_column = sort_column.desc()

        # Get filtered layer IDs with pagination
        paginated_query = filtered_query.order_by(sort_column).offset(page * limit).limit(limit)
        paginated_result = await db.execute(paginated_query)
        layer_groups = paginated_result.fetchall()
        
        print("These Are the layer groups: ", layer_groups)
        # Now get all organization access data for these specific layers

        # Format the response
        response = await _format_layer_groups_response(layer_groups, pagination_dict)

        # # Return clean JSON response using model_dump()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Layer groups retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error getting layer groups list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving layer groups: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test with org_id filter
    request = AdminFetchOrgLayerGroups(
        user_id=1,
        org_id=7,
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "name",
            "sort_dir": "asc"
        },

    )
    result = test_handler(handler, request, stage='dev')
    print(result)