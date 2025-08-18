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
from common.sqlalchemy_models.operations.map_layers import LayerList, LayerOrgAccess
from common.sqlalchemy_models.user.org import Organization
from common.utils.util_user_permissions import check_kitsa_admin_superadmin


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class AdminFetchOrgLayers(BaseModel):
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
                    "org_id": 15,
                    "is_public": True
                }
            }
        }
    }


class OrganizationInfo(BaseModel):
    """Organization information for layer access"""
    org_id: int
    org_uq_id: Optional[str] = None
    org_name: Optional[str] = None
    org_type: Optional[str] = None


class LayerWithOrgsResponse(BaseModel):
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
    organizations: List[OrganizationInfo] = []
    organization_count: int = 0


class AdminLayersListResponse(BaseModel):
    """Complete response model for admin layers list"""
    layers: List[LayerWithOrgsResponse]
    pagination: Dict[str, Any]
    filters: Optional[Dict[str, Any]] = None


def _build_filtered_query(filters: Optional[Dict[str, Any]] = None):
    """Build the base filtered query for layers with OR operations between filters"""
    
    # Start with base query for all active layers
    base_query = select(LayerList.id).where(LayerList.is_active == True)
    
    if not filters:
        return base_query
    
    # Collect all filter conditions
    filter_conditions = []
    
    # Handle org_id filter
    if filters.get('org_id'):
        org_condition = select(LayerList.id).join(
            LayerOrgAccess, LayerList.id == LayerOrgAccess.layer_id
        ).where(
            and_(
                LayerList.is_active == True,
                LayerOrgAccess.org_id == filters['org_id']
            )
        )
        filter_conditions.append(LayerList.id.in_(org_condition))
    
    # Handle is_public filter
    if 'is_public' in filters:
        filter_conditions.append(LayerList.is_public == filters['is_public'])
    
    # Handle layer_id filter
    if 'layer_id' in filters:
        filter_conditions.append(LayerList.layer_id == filters['layer_id'])
    
    # Apply OR operation between all filter conditions
    if filter_conditions:
        base_query = base_query.where(or_(*filter_conditions))
    
    return base_query


async def _format_layers_response(layers, pagination_dict, filters) -> AdminLayersListResponse:
    
    # Group organizations by layer using defaultdict
    layer_orgs_dict = defaultdict(list)
    layers_dict = {}
    
    # First pass: collect unique layers and group organizations by layer
    for row in layers:
        layer_id = row.id
        
        # Store layer info (only once per layer)
        if layer_id not in layers_dict:
            layers_dict[layer_id] = {
                'id': row.id,
                'layer_id': row.layer_id,
                'name': row.name,
                'is_active': row.is_active,
                'is_public': row.is_public,
                'l1_id': row.l1_id,
                'l1_name': row.l1_name,
                'l1_v_value': row.l1_v_value,
                'l1_v_label': row.l1_v_label,
                'l2_id': row.l2_id,
                'l2_name': row.l2_name,
                'l2_v_value': row.l2_v_value,
                'l2_v_label': row.l2_v_label,
                'l3_id': row.l3_id,
                'l3_name': row.l3_name,
                'l3_v_value': row.l3_v_value,
                'l3_v_label': row.l3_v_label,
            }
        
        # Add organization info if it exists
        if row.org_id is not None:
            org_info = OrganizationInfo(
                org_id=row.org_id,
                org_uq_id=row.org_uq_id,
                org_name=row.org_name,
                org_type=row.org_type
            )
            layer_orgs_dict[layer_id].append(org_info)
    
    # Second pass: create LayerWithOrgsResponse objects
    layer_responses = []
    
    for layer_id, layer_data in layers_dict.items():
        organizations = layer_orgs_dict[layer_id]
        
        layer_response = LayerWithOrgsResponse(
            **layer_data,
            organizations=organizations,
            organization_count=len(organizations)
        )
        
        layer_responses.append(layer_response)
        
    
    # Sort layers by name for consistent output
    layer_responses.sort(key=lambda x: x.name)
    
    return AdminLayersListResponse(
        layers=layer_responses,
        pagination=pagination_dict,
        filters=filters
    )


async def handler(form: AdminFetchOrgLayers, db: DBSession):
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
            sort_column = LayerList.name
        elif sort_by == "layer_id":
            sort_column = LayerList.layer_id
        elif sort_by == "is_public":
            sort_column = LayerList.is_public
        else:
            sort_column = LayerList.name  # default sort
        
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
                data=AdminLayersListResponse(
                    layers=[],
                    pagination=pagination_dict,
                    filters=filters
                ).model_dump()
            )

        # Now get all organization access data for these specific layers
        # This query gets ALL organizations for the filtered layers (not just the filtered org)
        stmt = select(
            LayerList,
            LayerOrgAccess.org_id,
            Organization.org_uq_id,
            Organization.name.label('org_name'),
            Organization.org_type
        ).select_from(
            LayerList
        ).join(
            LayerOrgAccess, LayerList.id == LayerOrgAccess.layer_id, isouter=True
        ).join(
            Organization, LayerOrgAccess.org_id == Organization.id, isouter=True
        ).where(
            LayerList.id.in_(filtered_layer_ids)
        ).order_by(sort_column)
        
        result = await db.execute(stmt)
        rows = result.all()
        
        # Convert rows to the expected format for _format_layers_response
        layers = []
        for layer_list, org_id, org_uq_id, org_name, org_type in rows:
            
            # Create a combined object with all the layer attributes plus org info
            layer_with_org = type('LayerWithOrg', (), {
                'id': layer_list.id,
                'layer_id': layer_list.layer_id,
                'name': layer_list.name,
                'is_active': layer_list.is_active,
                'is_public': layer_list.is_public,
                'l1_id': layer_list.l1_id,
                'l1_name': layer_list.l1_name,
                'l1_v_value': layer_list.l1_v_value,
                'l1_v_label': layer_list.l1_v_label,
                'l2_id': layer_list.l2_id,
                'l2_name': layer_list.l2_name,
                'l2_v_value': layer_list.l2_v_value,
                'l2_v_label': layer_list.l2_v_label,
                'l3_id': layer_list.l3_id,
                'l3_name': layer_list.l3_name,
                'l3_v_value': layer_list.l3_v_value,
                'l3_v_label': layer_list.l3_v_label,
                'org_id': org_id,
                'org_uq_id': org_uq_id,
                'org_name': org_name,
                'org_type': org_type
            })()
            
            layers.append(layer_with_org)
        
        # Format the response
        response = await _format_layers_response(layers, pagination_dict, filters)

        # Return clean JSON response using model_dump()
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
        pagination={
            "page": 0,
            "limit": 10,
            "sort_by": "name",
            "sort_dir": "asc"
        },
        filters={
            # "org_id": 1,  # Only show layers that organization 1 has access to
            # "layer_id": "us_county_disease_claims_icd10_layer", # Layer Name
            # "is_public": True  # Only show private layers
        }
    )
    result = test_handler(handler, request, stage='dev')
    print(result)