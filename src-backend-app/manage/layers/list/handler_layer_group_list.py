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


class AdminFetchLayerGroups(BaseModel):    
    """Fetch organization groups request model"""
    user_id: int = Field(..., description="User ID making the request - Added by system")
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
                }
            }
        }
    }




class LayerGroupsResponse(BaseModel):
    """Response model for a single group with its organizations"""
    group_id: int
    layer_group_name: str


class AdminGroupsListResponse(BaseModel):
    """Complete response model for admin layers list"""
    groups: List[LayerGroupsResponse]
    pagination: Dict[str, Any]



async def handler(form: AdminFetchLayerGroups, db: DBSession):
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
        
        stmt = select(LayerGroupList)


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

        paginated_query = stmt.order_by(sort_column).offset(page * limit).limit(limit)
        paginated_result = await db.execute(paginated_query)
        paginated_result = paginated_result.scalars().all()

        # Get pagination metadata
        pagination_dict = get_pagination_dict(
            total_count=len(paginated_result),
            page=page,
            limit=limit
        )

        if not paginated_result:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No groups found.",
                data=AdminGroupsListResponse(
                    groups=[],
                    pagination=pagination_dict,
                ).model_dump()
            )

        # Return clean JSON response using model_dump()
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Groups retrieved successfully",
            data=AdminGroupsListResponse(
                groups=[LayerGroupsResponse(
                    group_id=row.id,
                    layer_group_name=row.layer_group_name
                ) for row in paginated_result],
                pagination=pagination_dict
            ).model_dump()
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
    request = AdminFetchLayerGroups(
        user_id=1,
        pagination={
            "page": 1,
            "limit": 10,
            "sort_by": "group_id",
            "sort_dir": "asc"
        }
    )
    result = test_handler(handler, request, stage='dev')
    print(result)