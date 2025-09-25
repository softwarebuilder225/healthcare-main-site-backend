import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import HTTPException, status
from fastapi import Depends
from sqlalchemy import select, or_, and_, func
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


class AdminFetchOrgGroups(BaseModel):    
    """Fetch organization groups request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
    pagination: PaginationRequest = Field(default_factory=PaginationRequest, description="Pagination parameters")
    filters: Optional[Dict[str, Any]] = Field(None, description="Filters to apply to the group list")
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
                    "group_id": 1,
                    "org_id_list" : []
                }
            }
        }
    }


class OrganizationInfo(BaseModel):
    """Organization information for layer access"""
    id: int
    org_uq_id: Optional[str] = None
    name: Optional[str] = None
    org_type: Optional[str] = None


class LayerInfo(BaseModel):
    """Layer information for layer group"""
    id: int
    layer_table_name: str
    name: str
    map_properties: Any = {}  # Can be dict, list, or any JSON-serializable type
    is_active: bool = True
    is_public: bool = False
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


class GroupWithOrgsResponse(BaseModel):
    """Response model for a single group with its organizations"""
    group_id: int
    layer_group_name: str
    organizations: List[OrganizationInfo] = []
    organization_count: int = 0
    layers: List[LayerInfo] = []
    layer_count: int = 0


class AdminGroupsListResponse(BaseModel):
    """Complete response model for admin layers list"""
    groups: List[GroupWithOrgsResponse]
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


async def _format_groups_response(groups, pagination_dict, filters) -> AdminGroupsListResponse:
    
    # Group organizations and layers by group using defaultdict
    group_orgs_dict = defaultdict(list)
    group_layers_dict = defaultdict(list)
    groups_dict = {}
    
    # Keep track of seen orgs and layers to avoid duplicates
    seen_orgs = defaultdict(set)
    seen_layers = defaultdict(set)
    
    # First pass: collect unique groups and group organizations/layers by group
    for row in groups:
        group_id = row.id
        
        # Store group info (only once per group)
        if group_id not in groups_dict:
            groups_dict[group_id] = {
                'group_id': row.id,
                'layer_group_name': row.layer_group_name,
            }
        
        # Add organization info if it exists
        if hasattr(row, 'org_id') and row.org_id is not None:
            if row.org_id not in seen_orgs[group_id]:
                org_info = OrganizationInfo(
                    id=row.org_id,
                    org_uq_id=row.org_uq_id,
                    name=row.org_name,
                    org_type=row.org_type
                )
                group_orgs_dict[group_id].append(org_info)
                seen_orgs[group_id].add(row.org_id)
        
        # Add layer info if it exists
        if hasattr(row, 'layer_id') and row.layer_id is not None:
            if row.layer_id not in seen_layers[group_id]:
                layer_info = LayerInfo(
                    id=row.layer_id,
                    layer_table_name=row.layer_table_name,
                    name=row.layer_name,
                    map_properties=row.map_properties if row.map_properties is not None else {},
                    is_active=row.is_active if row.is_active is not None else True,
                    is_public=row.is_public if row.is_public is not None else False,
                    l1_id=row.l1_id,
                    l1_name=row.l1_name,
                    l1_v_value=row.l1_v_value,
                    l1_v_label=row.l1_v_label,
                    l2_id=row.l2_id,
                    l2_name=row.l2_name,
                    l2_v_value=row.l2_v_value,
                    l2_v_label=row.l2_v_label,
                    l3_id=row.l3_id,
                    l3_name=row.l3_name,
                    l3_v_value=row.l3_v_value,
                    l3_v_label=row.l3_v_label
                )
                group_layers_dict[group_id].append(layer_info)
                seen_layers[group_id].add(row.layer_id)
    
    # Second pass: create GroupWithOrgsResponse objects
    group_responses = []
    
    for group_id, group_data in groups_dict.items():
        organizations = group_orgs_dict[group_id]
        layers = group_layers_dict[group_id]
        
        group_response = GroupWithOrgsResponse(
            **group_data,
            organizations=organizations,
            organization_count=len(organizations),
            layers=layers,
            layer_count=len(layers)
        )
        
        group_responses.append(group_response)
        
    
    # Sort groups by name for consistent output
    group_responses.sort(key=lambda x: x.layer_group_name)
    
    return AdminGroupsListResponse(
        groups=group_responses,
        pagination=pagination_dict,
        filters=filters
    )


async def handler(form: AdminFetchOrgGroups, db: DBSession):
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
        
        # Count total groups from the filtered query
        count_query = select(func.count(func.distinct(filtered_query.subquery().c.id)))
        count_result = await db.execute(count_query)
        total_groups = count_result.scalar() or 0
        
        # Get pagination metadata
        pagination_dict = get_pagination_dict(
            total_count=total_groups,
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
        filtered_group_ids = [row[0] for row in paginated_result.all()]
        
        if not filtered_group_ids:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No groups found matching the filters.",
                data=AdminGroupsListResponse(
                    groups=[],
                    pagination=pagination_dict,
                    filters=filters
                ).model_dump()
            )

        # Now get all organization access data and layer data for these specific Groups
        # This query gets ALL organizations and layers for the filtered groups (not just the filtered orgs)
        stmt = select(
            LayerGroupList,
            GroupOrgAccess.org_id,
            Organization.org_uq_id,
            Organization.name.label('org_name'),
            Organization.org_type,
            LayerList.id.label('layer_id'),
            LayerList.layer_table_name,
            LayerList.name.label('layer_name'),
            LayerList.map_properties,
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
            LayerList.l3_v_label
        ).select_from(
            LayerGroupList
        ).join(
            GroupOrgAccess, LayerGroupList.id == GroupOrgAccess.layer_group_id, isouter=True
        ).join(
            Organization, GroupOrgAccess.org_id == Organization.id, isouter=True
        ).join(
            LayerList, LayerGroupList.id == LayerList.layer_group_id, isouter=True
        ).where(
            LayerGroupList.id.in_(filtered_group_ids)
        ).order_by(sort_column)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to the expected format for _format_groups_response
        groups = []
        for row in rows:
            (group_list, org_id, org_uq_id, org_name, org_type, 
             layer_id, layer_table_name, layer_name, map_properties, is_active, is_public,
             l1_id, l1_name, l1_v_value, l1_v_label,
             l2_id, l2_name, l2_v_value, l2_v_label,
             l3_id, l3_name, l3_v_value, l3_v_label) = row
            
            # Create a combined object with all the group attributes plus org and layer info
            group_with_org_layer = type('GroupWithOrgLayer', (), {
                'id': group_list.id,
                'group_id': group_list.id,
                'layer_group_name': group_list.layer_group_name,
                'org_id': org_id,
                'org_uq_id': org_uq_id,
                'org_name': org_name,
                'org_type': org_type,
                'layer_id': layer_id,
                'layer_table_name': layer_table_name,
                'layer_name': layer_name,
                'map_properties': map_properties,
                'is_active': is_active,
                'is_public': is_public,
                'l1_id': l1_id,
                'l1_name': l1_name,
                'l1_v_value': l1_v_value,
                'l1_v_label': l1_v_label,
                'l2_id': l2_id,
                'l2_name': l2_name,
                'l2_v_value': l2_v_value,
                'l2_v_label': l2_v_label,
                'l3_id': l3_id,
                'l3_name': l3_name,
                'l3_v_value': l3_v_value,
                'l3_v_label': l3_v_label
            })()
            
            groups.append(group_with_org_layer)
        
        # Format the response
        response = await _format_groups_response(groups, pagination_dict, filters)

        # Return clean JSON response using model_dump()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Groups retrieved successfully",
            data=response.model_dump()
        )
        
    except Exception as e:
        logger.error(f"Error getting groups list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving groups: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test with org_id filter
    request = AdminFetchOrgGroups(
        user_id=1,
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "name",
            "sort_dir": "asc"
        },
        filters={
            # Only show Organizations that have access to the specified group
            "group_id": 3,
            "org_id_list" : [1,2,3]
        }
    )
    result = test_handler(handler, request, stage='dev')
    print(result)