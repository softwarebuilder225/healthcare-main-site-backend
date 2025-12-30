from fastapi import APIRouter, Query, Depends
import logging

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext
from common.cache.route_cache import with_cache, with_cache_invalidation
from common.security import with_rate_limit

# Import handlers
from social.follow.handler_social_follow_create import handler as handler_follow_create, FollowCreateRequest
from social.follow.handler_social_follow_delete import handler as handler_unfollow, UnfollowRequest
from social.follow.handler_social_follow_list   import handler as handler_follow_list, FollowListRequest
from common.sqlalchemy_models.social.enums import EntityType

# Create router with prefix and tag
social_router = APIRouter()

logger = logging.getLogger(__name__)


# -----------------------------------------
# Follow Management
# -----------------------------------------

@with_rate_limit(requests=50, window=60)  # 50 follow actions per minute
@social_router.post("/follow", summary="Create follow relationship")
async def create_follow(
    request: FollowCreateRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Create a follow relationship. Follower is automatically determined from the logged-in user's context.
    
    - **following_type**: Type of entity being followed (USER or ORG)
    - **following_id**: ID of the entity being followed
    
    The follower is determined automatically:
    - If user has active_org_id set → Organization is following (follower_type=ORG, follower_id=active_org_id)
    - Otherwise → User is following (follower_type=USER, follower_id=user_id)
    
    Returns success confirmation when relationship is created.
    Prevents self-following and duplicate follows.
    
    Cache invalidation: Clears both the follower's "following" list and the following entity's "followers" list.
    """
    # Derive follower from user_context
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    if active_org_id:
        # Organization is following
        request.follower_type = EntityType.ORG
        request.follower_id = active_org_id
    else:
        # User is following
        request.follower_type = EntityType.USER
        request.follower_id = user_id
    
    result = await handler_follow_create(request, db)
    
    # Custom cache invalidation: Need to invalidate list cache for both entities
    from common.cache.route_cache import invalidate_cache_for_entities
    from common.cache.redis_config import get_redis_client
    
    try:
        redis = await get_redis_client()
        
        # Invalidate follower's "following" list
        await invalidate_cache_for_entities(
            keys=["social/follow/list"],
            invalidation_params={
                "entity_id": request.follower_id,
                "list_type": "following"
            },
            redis=redis
        )
        
        # Invalidate following entity's "followers" list
        await invalidate_cache_for_entities(
            keys=["social/follow/list"],
            invalidation_params={
                "entity_id": request.following_id,
                "list_type": "followers"
            },
            redis=redis
        )
    except Exception as e:
        logger.warning(f"Cache invalidation failed: {e}")
    
    return result


@with_rate_limit(requests=50, window=60)  # 50 unfollow actions per minute
@social_router.delete("/unfollow", summary="Remove follow relationship")
async def remove_follow(
    request: UnfollowRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Remove a follow relationship. Follower is automatically determined from the logged-in user's context.
    
    - **following_type**: Type of entity being unfollowed (USER or ORG)
    - **following_id**: ID of the entity being unfollowed
    
    The follower is determined automatically:
    - If user has active_org_id set → Organization is unfollowing (follower_type=ORG, follower_id=active_org_id)
    - Otherwise → User is unfollowing (follower_type=USER, follower_id=user_id)
    
    Idempotent operation - returns success even if relationship doesn't exist.
    
    Cache invalidation: Clears both the follower's "following" list and the following entity's "followers" list.
    """
    # Derive follower from user_context
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    if active_org_id:
        # Organization is unfollowing
        request.follower_type = EntityType.ORG
        request.follower_id = active_org_id
    else:
        # User is unfollowing
        request.follower_type = EntityType.USER
        request.follower_id = user_id
    
    result = await handler_unfollow(request, db)
    
    # Custom cache invalidation: Need to invalidate list cache for both entities
    from common.cache.route_cache import invalidate_cache_for_entities
    from common.cache.redis_config import get_redis_client
    
    try:
        redis = await get_redis_client()
        
        # Invalidate follower's "following" list
        await invalidate_cache_for_entities(
            keys=["social/follow/list"],
            invalidation_params={
                "entity_id": request.follower_id,
                "list_type": "following"
            },
            redis=redis
        )
        
        # Invalidate following entity's "followers" list
        await invalidate_cache_for_entities(
            keys=["social/follow/list"],
            invalidation_params={
                "entity_id": request.following_id,
                "list_type": "followers"
            },
            redis=redis
        )
    except Exception as e:
        logger.warning(f"Cache invalidation failed: {e}")
    
    return result


@with_rate_limit(requests=100, window=60)  # 100 list requests per minute
@social_router.get("/follow/list", summary="List followers or following")
@with_cache(
    key="social/follow/list",
    invalidation_keys=["entity_id", "list_type"],
    ttl=300  # 5 minutes cache
)
async def list_follow(
    user_context: CurrentUserContext,
    db: DBSession,
    entity_type: str = Query(..., description="Type of entity (USER or ORG)"),
    entity_id: int = Query(..., description="ID of the entity"),
    list_type: str = Query(..., description="Type of list (followers or following)"),
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of items per page")
):
    """
    Get list of followers or following for an entity.
    
    - **entity_type**: Type of entity (USER or ORG)
    - **entity_id**: ID of the entity
    - **list_type**: "followers" (entities following this entity) or "following" (entities this entity follows)
    - **page**: Page number for pagination (0-based)
    - **limit**: Number of results per page (max 100)
    
    Returns paginated list with entity details (name, photo, etc.) and pagination metadata.
    Cache key includes entity_id and list_type for precise invalidation.
    """
    request = FollowListRequest(
        entity_type=entity_type,
        entity_id=entity_id,
        list_type=list_type,
        page=page,
        limit=limit
    )
    return await handler_follow_list(request, db)
