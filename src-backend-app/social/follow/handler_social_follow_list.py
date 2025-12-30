import logging
from typing import Optional, Literal, Dict, List, Any
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, and_, or_, func

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Follow
from common.sqlalchemy_models.social.enums import EntityType
from common.utils.utils_user_details import _get_user_details, _get_org_details
from common.utils.pagination import get_pagination_dict

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class FollowListRequest(BaseModel):
    """Request model for listing followers/following"""
    entity_type: EntityType = Field(..., description="Type of entity (USER or ORG)")
    entity_id: int = Field(..., description="ID of the entity")
    list_type: Literal["followers", "following"] = Field(..., description="Type of list to retrieve")
    page: int = Field(default=0, ge=0, description="Page number (0-based indexing)")
    limit: int = Field(default=20, ge=1, le=100, description="Number of items per page")
    
    @field_validator('entity_type')
    @classmethod
    def validate_entity_type(cls, v):
        if v not in [EntityType.USER, EntityType.ORG]:
            raise ValueError("Entity type must be USER or ORG")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "entity_type": "USER",
                "entity_id": 123,
                "list_type": "following",
                "page": 0,
                "limit": 20
            }
        }
    }


class EntityInfo(BaseModel):
    """Information about a user or organization"""
    entity_type: str
    entity_id: int
    name: str
    photo_url: Optional[str] = None
    profile_id: Optional[str] = None  # For organizations (e.g., 'kitsa')


async def handler(request: FollowListRequest, db: DBSession):
    """
    List followers and/or following for an entity.
    
    Logic:
    - Query Follow table based on list_type
    - Fetch entity details (names, photos)
    - Return paginated results
    """
    try:
        result_data: Dict[str, Any] = {}
        
        # Get following list (entities this entity is following)
        if request.list_type == "following":
            following_query = select(
                Follow.following_user_id,
                Follow.following_org_id
            ).where(
                and_(
                    Follow.follower_user_id == (request.entity_id if request.entity_type == EntityType.USER else None),
                    Follow.follower_org_id == (request.entity_id if request.entity_type == EntityType.ORG else None)
                )
            ).offset(request.page * request.limit).limit(request.limit)
            
            following_result = await db.execute(following_query)
            following_rows = following_result.all()
            
            # Separate user IDs and org IDs
            following_user_ids = [row.following_user_id for row in following_rows if row.following_user_id]
            following_org_ids = [row.following_org_id for row in following_rows if row.following_org_id]
            
            # Get details
            following_list: List[EntityInfo] = []
            
            if following_user_ids:
                user_details = await _get_user_details(db, following_user_ids)
                for user_id in following_user_ids:
                    details = user_details.get(user_id, {})
                    following_list.append(EntityInfo(
                        entity_type="USER",
                        entity_id=user_id,
                        name=details.get("name", "Unknown User"),
                        photo_url=details.get("photo_url")
                    ))
            
            if following_org_ids:
                org_details = await _get_org_details(db, following_org_ids)
                for org_id in following_org_ids:
                    details = org_details.get(org_id, {})
                    following_list.append(EntityInfo(
                        entity_type="ORG",
                        entity_id=org_id,
                        name=details.get("name", "Unknown Organization"),
                        photo_url=details.get("photo_url"),
                        profile_id=details.get("profile_id")
                    ))
            
            # Get total count for following
            following_count_query = select(func.count()).select_from(Follow).where(
                and_(
                    Follow.follower_user_id == (request.entity_id if request.entity_type == EntityType.USER else None),
                    Follow.follower_org_id == (request.entity_id if request.entity_type == EntityType.ORG else None)
                )
            )
            following_count_result = await db.execute(following_count_query)
            following_total = following_count_result.scalar() or 0
            
            result_data = {
                "data": [item.model_dump() for item in following_list],
                "pagination": get_pagination_dict(
                    total_count=following_total,
                    page=request.page,
                    limit=request.limit
                )
            }
        
        # Get followers list (entities following this entity)
        if request.list_type == "followers":
            followers_query = select(
                Follow.follower_user_id,
                Follow.follower_org_id
            ).where(
                and_(
                    Follow.following_user_id == (request.entity_id if request.entity_type == EntityType.USER else None),
                    Follow.following_org_id == (request.entity_id if request.entity_type == EntityType.ORG else None)
                )
            ).offset(request.page * request.limit).limit(request.limit)
            
            followers_result = await db.execute(followers_query)
            followers_rows = followers_result.all()
            
            # Separate user IDs and org IDs
            follower_user_ids = [row.follower_user_id for row in followers_rows if row.follower_user_id]
            follower_org_ids = [row.follower_org_id for row in followers_rows if row.follower_org_id]
            
            # Get details
            followers_list: List[EntityInfo] = []
            
            if follower_user_ids:
                user_details = await _get_user_details(db, follower_user_ids)
                for user_id in follower_user_ids:
                    details = user_details.get(user_id, {})
                    followers_list.append(EntityInfo(
                        entity_type="USER",
                        entity_id=user_id,
                        name=details.get("name", "Unknown User"),
                        photo_url=details.get("photo_url")
                    ))
            
            if follower_org_ids:
                org_details = await _get_org_details(db, follower_org_ids)
                for org_id in follower_org_ids:
                    details = org_details.get(org_id, {})
                    followers_list.append(EntityInfo(
                        entity_type="ORG",
                        entity_id=org_id,
                        name=details.get("name", "Unknown Organization"),
                        photo_url=details.get("photo_url"),
                        profile_id=details.get("profile_id")
                    ))
            
            # Get total count for followers
            followers_count_query = select(func.count()).select_from(Follow).where(
                and_(
                    Follow.following_user_id == (request.entity_id if request.entity_type == EntityType.USER else None),
                    Follow.following_org_id == (request.entity_id if request.entity_type == EntityType.ORG else None)
                )
            )
            followers_count_result = await db.execute(followers_count_query)
            followers_total = followers_count_result.scalar() or 0
            
            result_data = {
                "data": [item.model_dump() for item in followers_list],
                "pagination": get_pagination_dict(
                    total_count=followers_total,
                    page=request.page,
                    limit=request.limit
                )
            }
        
        logger.info(f"Retrieved {request.list_type} for {request.entity_type.value}:{request.entity_id}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Successful",
            data=result_data
        )
        
    except Exception as e:
        logger.error(f"Error retrieving follow list: {str(e)}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message=f"Error retrieving follow list: {str(e)}",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test case: Get following list for a user
    request = FollowListRequest(
        entity_type=EntityType.USER,
        entity_id=1,
        list_type="following",
        page=0,
        limit=20
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
