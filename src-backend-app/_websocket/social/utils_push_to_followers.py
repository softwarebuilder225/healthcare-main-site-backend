"""
Utility functions for pushing post updates to followers via WebSocket

PURPOSE:
- Query followers of poster (user or org)
- Push real-time notifications to connected followers
- Invalidate cache for offline followers
- Smart hybrid approach: Push to online, cache invalidation for offline

USAGE:
When post is created/edited/deleted, call:
    await push_post_update_to_followers(
        db=db,
        user_id=user_id,
        org_id=org_id,
        update_type="post_created",
        post_data={...}
    )
"""
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from common.utils.utils_websocket import websocket_manager
from common.cache.route_cache import invalidate_cache_for_entities
from common.cache.redis_config import get_redis_client
from common.sqlalchemy_models.social.social_media import Follow

logger = logging.getLogger(__name__)


async def get_follower_user_ids(
    db: AsyncSession,
    poster_user_id: int,
    poster_org_id: Optional[int]
) -> List[int]:
    """
    Get list of user_ids who follow the poster.
    
    Args:
        db: Database session
        poster_user_id: User ID of poster (always set)
        poster_org_id: Org ID if posting as org (None if personal post)
    
    Returns:
        List of user_ids who follow this poster
    
    Logic:
    - If org post: Get users following this org
    - If personal post: Get users following this user
    - Fast indexed query on follows table
    """
    try:
        # Determine what entity is being followed
        if poster_org_id:
            # Org post: Find users following this org
            query = select(Follow.follower_user_id).where(
                Follow.following_org_id == poster_org_id,
                Follow.follower_user_id.isnot(None)  # Only user followers (not org followers)
            ).distinct()
        else:
            # Personal post: Find users following this user
            query = select(Follow.follower_user_id).where(
                Follow.following_user_id == poster_user_id,
                Follow.follower_user_id.isnot(None)  # Only user followers
            ).distinct()
        
        result = await db.execute(query)
        follower_user_ids = [row[0] for row in result.fetchall() if row[0] is not None]
        
        logger.info(
            f"Found {len(follower_user_ids)} followers for "
            f"{'org_id=' + str(poster_org_id) if poster_org_id else 'user_id=' + str(poster_user_id)}"
        )
        
        return follower_user_ids
    
    except Exception as e:
        logger.error(f"Error getting follower user IDs: {e}", exc_info=True)
        return []


async def push_post_update_to_followers(
    db: AsyncSession,
    user_id: int,
    org_id: Optional[int],
    update_type: str,
    post_data: Dict[str, Any],
    post_uq_id: Optional[str] = None
) -> Dict[str, int]:
    """
    Push post update to followers via WebSocket and invalidate cache for offline users.
    
    HYBRID APPROACH:
    - Online followers: Get real-time push notification via WebSocket
    - Offline followers: Cache invalidated (will see update on next load)
    
    Args:
        db: Database session
        user_id: Poster's user ID (always set)
        org_id: Poster's org ID (None if personal post)
        update_type: "post_created" | "post_edited" | "post_deleted"
        post_data: Post data to send (full post or just post_uq_id for deletion)
        post_uq_id: Post unique ID (for cache invalidation)
    
    Returns:
        Dict with stats: {"pushed": N, "cache_invalidated": M, "total_followers": X}
    """
    stats = {
        "pushed": 0,
        "cache_invalidated": 0,
        "total_followers": 0
    }
    
    try:
        # 1. Get all followers
        follower_user_ids = await get_follower_user_ids(db, user_id, org_id)
        
        # Include poster themselves (they should see their own post)
        all_affected_user_ids = [user_id] + follower_user_ids
        stats["total_followers"] = len(follower_user_ids)
        
        # 2. Prepare message for WebSocket push
        message_data = {
            "type": update_type,
            "action": "social_feed_push",
            "data": post_data
        }
        
        # 3. Try pushing to each user - split into online vs offline
        offline_user_ids = []
        
        for follower_id in all_affected_user_ids:
            # Check if user has active WebSocket connection
            # Try multiple org contexts since user might be connected in any org or without org
            # Format: "org_id-user_id" or "None-user_id"
            
            pushed = False
            
            # Try sending to user in their current poster's org context
            if org_id is not None:
                user_key = f"{org_id}-{follower_id}"
                if user_key in websocket_manager.user_connections:
                    try:
                        await websocket_manager.send_to_user(
                            org_id=org_id,
                            user_id=follower_id,
                            message=message_data
                        )
                        stats["pushed"] += 1
                        pushed = True
                        logger.debug(f"Pushed {update_type} to user {follower_id} (org context)")
                    except Exception as e:
                        logger.warning(f"Failed to push to user {follower_id} in org context: {e}")
            
            # Also try sending to user without org context (for personal accounts)
            if not pushed:
                user_key_no_org = f"None-{follower_id}"
                if user_key_no_org in websocket_manager.user_connections:
                    try:
                        await websocket_manager.send_to_user(
                            org_id=None,
                            user_id=follower_id,
                            message=message_data
                        )
                        stats["pushed"] += 1
                        pushed = True
                        logger.debug(f"Pushed {update_type} to user {follower_id} (non-org context)")
                    except Exception as e:
                        logger.warning(f"Failed to push to user {follower_id} in non-org context: {e}")
            
            # If not pushed via WebSocket, add to offline list for cache invalidation
            if not pushed:
                offline_user_ids.append(follower_id)
        
        # 4. Invalidate cache for offline users (batch operation)
        if offline_user_ids:
            try:
                redis = await get_redis_client()
                
                # Pass all offline user IDs at once - function handles list expansion
                await invalidate_cache_for_entities(
                    keys=["social/feed"],
                    invalidation_params={"user_id": offline_user_ids},  # List passed directly
                    redis=redis
                )
                
                stats["cache_invalidated"] = len(offline_user_ids)
                
                logger.info(
                    f"Invalidated cache for {len(offline_user_ids)} offline users"
                )
            
            except Exception as e:
                logger.error(f"Cache invalidation failed: {e}", exc_info=True)
        
        # 5. Also invalidate poster's own cache (always)
        try:
            redis = await get_redis_client()
            await invalidate_cache_for_entities(
                keys=["social/feed", "social/posts/list"],
                invalidation_params={"user_id": user_id},
                redis=redis
            )
        except Exception as e:
            logger.warning(f"Failed to invalidate poster's cache: {e}")
        
        logger.info(
            f"Post update pushed: type={update_type}, "
            f"pushed={stats['pushed']}, "
            f"cache_invalidated={stats['cache_invalidated']}, "
            f"total_followers={stats['total_followers']}"
        )
        
        return stats
    
    except Exception as e:
        logger.error(f"Error pushing post update to followers: {e}", exc_info=True)
        return stats


async def notify_followers_post_created(
    db: AsyncSession,
    user_id: int,
    org_id: Optional[int],
    post_data: Dict[str, Any]
) -> Dict[str, int]:
    """
    Notify followers when new post is created.
    
    Convenience wrapper for push_post_update_to_followers.
    """
    return await push_post_update_to_followers(
        db=db,
        user_id=user_id,
        org_id=org_id,
        update_type="post_created",
        post_data=post_data,
        post_uq_id=post_data.get("post_uq_id")
    )


async def notify_followers_post_edited(
    db: AsyncSession,
    user_id: int,
    org_id: Optional[int],
    post_data: Dict[str, Any]
) -> Dict[str, int]:
    """
    Notify followers when post is edited.
    
    Convenience wrapper for push_post_update_to_followers.
    """
    return await push_post_update_to_followers(
        db=db,
        user_id=user_id,
        org_id=org_id,
        update_type="post_edited",
        post_data=post_data,
        post_uq_id=post_data.get("post_uq_id")
    )


async def notify_followers_post_deleted(
    db: AsyncSession,
    user_id: int,
    org_id: Optional[int],
    post_uq_id: str
) -> Dict[str, int]:
    """
    Notify followers when post is deleted.
    
    Sends minimal data (just post_uq_id) since post content is removed.
    """
    return await push_post_update_to_followers(
        db=db,
        user_id=user_id,
        org_id=org_id,
        update_type="post_deleted",
        post_data={"post_uq_id": post_uq_id},
        post_uq_id=post_uq_id
    )
