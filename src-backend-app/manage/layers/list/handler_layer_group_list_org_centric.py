import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from sqlalchemy import select, func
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


class AdminFetchOrgGroupLayers(BaseModel):
    """Fetch organization layers request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the layer list")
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
                    "org_id_list": [],
                    "group_id": "3"
                }
            }
        }
    }




class LayerGroupInfo(BaseModel):
    """Response model for a single layer with its organizations"""
    id: int
    layer_group_name: str



class OrganizationWithLayerGroupsResponse(BaseModel):
    """Organization information for layer access"""
    org_id: int
    org_uq_id: Optional[str] = None
    org_name: Optional[str] = None
    org_type: Optional[str] = None
    layer_groups: Optional[List[LayerGroupInfo]] = None
    layer_group_count: int = 0


class AdminOrgLayerGroupsListResponse(BaseModel):
    """Complete response model for admin layers list"""
    orgs: List[OrganizationWithLayerGroupsResponse] 
    pagination: Dict[str, Any]
    filters: Optional[Dict[str, Any]] = None


def _build_filtered_query(filters: Optional[Dict[str, Any]] = None):
    """Build the base filtered query for groups"""
    
    base_query = select(LayerGroupList.id, LayerGroupList.layer_group_name)
    
    # Start with base query for groups
    if filters:
        base_query = base_query.join(
            GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id
        )
        
        if filters.get('group_id'):
            
            condition = GroupOrgAccess.layer_group_id == filters['group_id']
            
            base_query = base_query.where(condition)
            
            
        if filters.get('org_id_list'):
            
            condition = GroupOrgAccess.org_id.in_(filters['org_id_list'])
            base_query = base_query.where(condition)


    return base_query

async def _format_layers_response(layers, pagination_dict, filters) -> AdminOrgLayerGroupsListResponse:
    
    # Group organizations by layer using defaultdict
    org_layers_dict = defaultdict(list)
    
    # First pass: group layers by organization
    for row in layers:
        org_layers_dict[row.org_id].append(row)
    
# Second pass: create OrgLayerResponse objects
    org_layers: Dict[int, OrganizationWithLayerGroupsResponse] = {}
    for org_id, org_layer_list in org_layers_dict.items():
        first_layer = org_layer_list[0]  # Get org info from first layer
        layer_groups_in_org : List[LayerGroupInfo] = [
            LayerGroupInfo(
                id=layer_group.id,
                layer_group_name=layer_group.layer_group_name
            ) for layer_group in org_layer_list
        ]
        if org_id is None:
            org_id = 0
        org_layers[org_id] = OrganizationWithLayerGroupsResponse(
            org_id=org_id,
            org_uq_id=first_layer.org_uq_id,
            org_name=first_layer.org_name,
            org_type=first_layer.org_type,
            layer_groups=layer_groups_in_org,
            layer_group_count=len(layer_groups_in_org)
        )
    return AdminOrgLayerGroupsListResponse(
        orgs=list(org_layers.values()),
        pagination=pagination_dict,
        filters=filters
    )

 


async def handler(form: AdminFetchOrgGroupLayers, db: DBSession):
    try:
        admin_user_id = form.user_id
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
        
        # Get filters
        filters = form.filters or {}
        
        # Build the filtered query (this contains all filter logic in one place)
        filtered_query = _build_filtered_query(filters)
        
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
            sort_column = LayerGroupList.layer_group_name
        elif sort_by == "group_id":
            sort_column = LayerGroupList.id
        else:
            sort_column = LayerGroupList.layer_group_name  # default sort
        
        # Apply sort direction
        if sort_dir.lower() == "desc":
            sort_column = sort_column.desc()

        # Get filtered layer IDs with pagination
        paginated_query = filtered_query.order_by(sort_column).offset(page * limit).limit(limit)
        paginated_result = await db.execute(paginated_query)
        filtered_layer_ids = [row[0] for row in paginated_result.all()]
        
        if not filtered_layer_ids:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No layers found matching the filters.",
                data=AdminOrgLayerGroupsListResponse(
                    orgs=[],
                    pagination=pagination_dict,
                    filters=filters
                ).model_dump()
            )

        # Now get all organization access data for these specific layers
        # Apply the same org filter to ensure we only get the requested organizations
        stmt = select(
            LayerGroupList,
            GroupOrgAccess.org_id,
            Organization.org_uq_id,
            Organization.name.label('org_name'),
            Organization.org_type
        ).select_from(
            LayerGroupList
        ).join(
            GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id, isouter=True
        ).join(
            Organization, GroupOrgAccess.org_id == Organization.id, isouter=True
        ).where(
            LayerGroupList.id.in_(filtered_layer_ids)
        )
        
        # Apply the same org filter to this query if specified
        if filters.get('org_id_list'):
            stmt = stmt.where(GroupOrgAccess.org_id.in_(filters['org_id_list']))
            
        stmt = stmt.order_by(sort_column)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to the expected format for _format_layers_response
        layers = []
        for layer_list, org_id, org_uq_id, org_name, org_type in rows:
            
            # Create a combined object with all the layer attributes plus org info
            layer_with_org = type('LayerGroupWithOrg', (), {
                'id': layer_list.id,
                'layer_group_name': layer_list.layer_group_name,
                'org_id': org_id,
                'org_uq_id': org_uq_id,
                'org_name': org_name,
                'org_type': org_type,
            })()
            
            layers.append(layer_with_org)
        
        # Format the response
        response = await _format_layers_response(layers, pagination_dict, filters)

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
    request = AdminFetchOrgGroupLayers(
        user_id=1,
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "name",
            "sort_dir": "asc"
        },
        filters={
            "org_id_list": [3],
            # "group_id": 5
        }
    )
    result = test_handler(handler, request, stage='dev')
    print(result)