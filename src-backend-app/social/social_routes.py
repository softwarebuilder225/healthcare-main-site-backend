from fastapi import APIRouter, Query, Request
import asyncio
import logging
from typing import List, Optional

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext
from common.cache.route_cache import with_cache, with_cache_invalidation, invalidate_cache_for_entities
from common.cache.redis_config import get_redis_client
from common.security import with_rate_limit

# Import handlers
from social.follow.handler_social_follow_create import handler as handler_follow_create, FollowCreateRequest
from social.follow.handler_social_follow_delete import handler as handler_unfollow, UnfollowRequest
from social.follow.handler_social_follow_list   import handler as handler_follow_list, FollowListRequest
from social.posts.write.handler_social_posts_write import (
    handler as handler_post_create, 
    PostCreateRequest,
    parse_post_create_request
)
from social.posts.write.handler_social_posts_edit import (
    handler as handler_post_edit, 
    PostEditRequest,
    parse_post_edit_request
)
from social.posts.write.handler_social_posts_delete import handler as handler_post_delete, PostDeleteRequest
from social.posts.feed.handler_social_posts_feed_get import handler as handler_feed_get, FeedRequest

# Engagement handlers (like, unlike, view, repost)
from social.posts.engagement.handler_social_posts_like import handler as handler_post_like, LikeRequest
from social.posts.engagement.handler_social_posts_unlike import handler as handler_post_unlike, UnlikeRequest
from social.posts.engagement.handler_social_posts_view import handler as handler_post_view, PostViewRequest
from social.posts.engagement.handler_social_posts_repost import handler as handler_post_repost, RepostRequest
from social.posts.engagement.handler_social_posts_engagement_status import handler as handler_engagement_status, EngagementStatusRequest

# Comment handlers (create, list, delete)
from social.posts.comments.handler_social_posts_comment_create import handler as handler_comment_create, CommentCreateRequest
from social.posts.comments.handler_social_posts_comment_list import handler as handler_comment_list, CommentListRequest
from social.posts.comments.handler_social_posts_comment_delete import handler as handler_comment_delete, CommentDeleteRequest

# Bookmark handlers (create, delete, list)
from social.posts.bookmark.handler_social_posts_bookmark_create import handler as handler_bookmark_create, BookmarkCreateRequest
from social.posts.bookmark.handler_social_posts_bookmark_delete import handler as handler_bookmark_delete, BookmarkDeleteRequest
from social.posts.bookmark.handler_social_posts_bookmark_list import handler as handler_bookmark_list, BookmarkListRequest

from _websocket.social.utils_push_to_followers import (
    notify_followers_post_created,
    notify_followers_post_edited,
    notify_followers_post_deleted,
)

# Post template handlers (public read)
from social.post_templates.handler_social_post_templates_list import (
    handler_list_active_templates,
    handler_get_active_template,
)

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
    Create a follow relationship. The follower is automatically set to the logged-in user.
    
    - **following_type**: Type of entity being followed (USER or ORG)
    - **following_id**: ID of the entity being followed
    
    Only users can follow. The follower is always the logged-in user.
    
    Returns success confirmation when relationship is created.
    Prevents self-following and duplicate follows.
    
    Cache invalidation: Clears both the follower's "following" list and the following entity's "followers" list.
    """
    # Follower is always the logged-in user
    user_id = user_context["user_id"]
    request.follower_id = user_id
    
    result = await handler_follow_create(request, db)
    
    # Custom cache invalidation: Need to invalidate list cache for both entities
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
    Remove a follow relationship. The follower is automatically set to the logged-in user.
    
    - **following_type**: Type of entity being unfollowed (USER or ORG)
    - **following_id**: ID of the entity being unfollowed
    
    Only users can unfollow. The follower is always the logged-in user.
    
    Idempotent operation - returns success even if relationship doesn't exist.
    
    Cache invalidation: Clears both the follower's "following" list and the following entity's "followers" list.
    """
    # Follower is always the logged-in user
    user_id = user_context["user_id"]
    request.follower_id = user_id
    
    result = await handler_unfollow(request, db)
    
    # Custom cache invalidation: Need to invalidate list cache for both entities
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


# -----------------------------------------
# Post Management
# -----------------------------------------

@with_rate_limit(requests=30, window=60)  # 30 post creations per minute
@social_router.post("/posts/create", summary="Create a new post")
async def create_post(
    http_request: Request,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Create a new post with optional media attachments.
    
    Supports both JSON and multipart/form-data content types.
    
    **JSON Body** (PostCreateRequest):
    - **content**: Post text content (1-10,000 characters) - REQUIRED
    - **post_type**: Type of post (create, trial_announcement, article, etc.) - default: "create"
    - **visibility**: Visibility level (public, network, organization, private) - default: "public"
    - **tags**: Array of strings, e.g., ["tag1", "tag2"] (max 20, each max 50 chars) - optional
    - **parent_post_id**: ID of parent post for reposts - optional
    
    **Multipart/Form-Data** (for media uploads):
    - **content**: Post text content (1-10,000 characters) - REQUIRED
    - **post_type**: Type of post - optional, default: "general"
    - **visibility**: Visibility level - optional, default: "public"
    - **tags**: JSON string array or comma-separated - optional
    - **parent_post_id**: ID of parent post - optional
    - **media[N][file]**: File to upload - optional
    - **media[N][media_type]**: Type (image, video, pdf, document) - required if file provided
    - **media[N][alt_text]**: Alt text - optional
    - **media[N][media_order]**: Display order (0-based) - optional
    
    **Media Upload**:
    - Max 10 media files per post
    - Files embedded directly in media objects
    - Images: Automatically generates original, thumbnail, and medium sizes
    - Videos: 500MB max, 10min duration max
    - Documents: 25MB max
    - Stored in S3: `public/social/posts/org/{org_id}/{post_uq_id}/{user_id}/` or `public/social/posts/{user_id}/{post_uq_id}/`
    - Automatic cleanup if post creation fails
    
    **Poster Identity**:
    - If user has active_org_id set → Post as organization
    - Otherwise → Post as user
    - User ID always tracked (who created the post)
    
    **Returns**: Complete post details including ID, engagement counts, and media count.
    
    **Cache invalidation**: Clears feed cache for the poster (user or org).
    """
    # Check content type to determine parsing method
    content_type = http_request.headers.get("content-type", "").lower()
    
    if "multipart/form-data" in content_type:
        # Parse multipart form data using custom parser
        request = await parse_post_create_request(http_request)
    else:
        # Parse JSON body (let FastAPI handle it normally)
        body = await http_request.json()
        request = PostCreateRequest(**body)
    
    # Derive poster from user_context
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    # Always set user_id (who is posting)
    request.user_id = user_id
    
    # Set organization_id if posting as org
    if active_org_id:
        request.organization_id = active_org_id
    else:
        request.organization_id = None
    
    result = await handler_post_create(request, db)

    if result.data:
        # Invalidate feed cache for the poster immediately (before background task runs)
        try:
            redis = await get_redis_client()
            if redis:
                await invalidate_cache_for_entities(
                    keys=["social/feed", "social/posts/list"],
                    invalidation_params={"user_id": user_id},
                    redis=redis
                )
                logger.info(f"Invalidated feed cache for user_id={user_id} after post creation")
        except Exception as e:
            logger.warning(f"Feed cache invalidation failed after post creation: {e}")

        # Push to followers in background (non-blocking).
        # notify_followers_post_created opens its own DB session so it is safe
        # to run after the request's session closes.
        try:
            asyncio.create_task(
                notify_followers_post_created(
                    user_id=user_id,
                    org_id=active_org_id,
                    post_data=result.data
                )
            )
            logger.info(
                f"Post created and push notification scheduled: "
                f"post_uq_id={result.data.get('post_uq_id')}, user_id={user_id}, org_id={active_org_id}"
            )
        except Exception as e:
            logger.warning(f"Failed to schedule push notification: {e}")

    return result


@with_rate_limit(requests=30, window=60)  # 30 post edits per minute
@social_router.put("/posts/edit", summary="Edit an existing post")
async def edit_post(
    http_request: Request,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Edit an existing post with optional media management.
    
    Supports both JSON and multipart/form-data content types.
    
    **JSON Body** (PostEditRequest):
    - **post_uq_id**: Unique ID of the post to edit - REQUIRED
    - **content**: Updated post text (1-10,000 characters) - optional
    - **tags**: Array of strings, e.g., ["tag1", "tag2"] (max 20, each max 50 chars) - optional
    - **delete_media_ids**: Array of media IDs to delete, e.g., [1, 2, 3] - optional
    - **add_media**: Array of media objects (files embedded) - optional
      - **file**: The actual file to upload
      - **media_type**: Type (image, video, pdf, document)
      - **alt_text**: Alt text for accessibility - optional
      - **media_order**: Display order (0-based) - optional
    
    **Multipart/Form-Data** (for media uploads):
    - **post_uq_id**: Unique ID of the post to edit - REQUIRED
    - **content**: Updated post text (1-10,000 characters) - optional
    - **tags**: JSON string array or comma-separated - optional
    - **delete_media_ids**: JSON string array or comma-separated - optional, e.g., "[1,2,3]" or "1,2,3"
    - **add_media[N][file]**: File to upload - optional
    - **add_media[N][media_type]**: Type (image, video, pdf, document) - required if file provided
    - **add_media[N][alt_text]**: Alt text - optional
    - **add_media[N][media_order]**: Display order (0-based) - optional
    
    **Media Management**:
    - Can add new media files (max 10 total per post)
    - Can delete existing media by ID
    - Files embedded directly in add_media objects
    - Images: Automatically generates original, thumbnail, and medium sizes
    - Deleted media automatically removed from S3
    - Automatic cleanup if edit fails
    
    **Permissions**:
    - Must be the post creator (user_id matches) OR
    - Organization admin/superadmin can edit posts from their organization
    
    **Editing Rules**:
    - Cannot change post_type or visibility (use delete + recreate instead)
    - Sets is_edited = true and edited_at timestamp
    - If no changes provided, returns current post state
    - When org admin edits, user_id updates to editor and old user media cleaned
    
    **Returns**: Complete updated post details including media count.
    
    **Cache invalidation**: Clears feed cache and post detail cache.
    """
    # Check content type to determine parsing method
    content_type = http_request.headers.get("content-type", "").lower()
    
    if "multipart/form-data" in content_type:
        # Parse multipart form data using custom parser
        request = await parse_post_edit_request(http_request)
    else:
        # Parse JSON body (let FastAPI handle it normally)
        body = await http_request.json()
        request = PostEditRequest(**body)
    
    # Derive editor from user_context
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    # Set user_id and organization_id for ownership verification
    request.user_id = user_id
    request.organization_id = active_org_id
    
    result = await handler_post_edit(request, db)

    if result.data:
        # Invalidate feed cache for the poster immediately (before background task runs)
        try:
            redis = await get_redis_client()
            if redis:
                await invalidate_cache_for_entities(
                    keys=["social/feed", "social/posts/list"],
                    invalidation_params={"user_id": user_id},
                    redis=redis
                )
                logger.info(f"Invalidated feed cache for user_id={user_id} after post edit")
        except Exception as e:
            logger.warning(f"Feed cache invalidation failed after post edit: {e}")

        # Push to followers in background (non-blocking).
        # notify_followers_post_edited opens its own DB session so it is safe
        # to run after the request's session closes.
        try:
            asyncio.create_task(
                notify_followers_post_edited(
                    user_id=user_id,
                    org_id=active_org_id,
                    post_data=result.data
                )
            )
            logger.info(
                f"Post edited and push notification scheduled: "
                f"post_uq_id={request.post_uq_id}, user_id={user_id}, org_id={active_org_id}"
            )
        except Exception as e:
            logger.warning(f"Failed to schedule push notification: {e}")

    return result


@with_rate_limit(requests=30, window=60)  # 30 post deletions per minute
@social_router.post("/posts/delete", summary="Delete a post")
async def delete_post(
    request: PostDeleteRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Delete a post or specific media from a post.
    
    **JSON Body** (PostDeleteRequest):
    - **post_uq_id**: Unique ID of the post - REQUIRED
    - **media_ids**: Optional array of media IDs to delete, e.g., [1, 2, 3] - OPTIONAL
      - If provided: Only deletes specified media files (post remains)
      - If not provided: Deletes entire post (soft delete)
    
    **Permissions**:
    - Post creator can delete their own post/media
    - Organization admin/superadmin can delete posts/media from their organization
    - Kitsa admin/superadmin can delete any post/media
    
    **Behavior**:
    - **Delete entire post** (when media_ids not provided):
      - Soft delete (sets is_deleted = true)
      - Automatically removes all associated media from S3
      - Post remains in database for audit/recovery
    - **Delete specific media** (when media_ids provided):
      - Permanently removes specified media from database
      - Removes media files from S3
      - Post remains active with remaining media
    
    **Returns**: Deletion confirmation with timestamp, media count, and post_deleted flag.
    
    **Cache invalidation**: Clears feed cache and post detail cache.
    
    **Example JSON Body (Delete entire post)**:
    ```json
    {
      "post_uq_id": "2014309371048792339"
    }
    ```
    
    **Example JSON Body (Delete only media)**:
    ```json
    {
      "post_uq_id": "2014309371048792339",
      "media_ids": [1, 2, 3]
    }
    ```
    """
    # Derive user context
    user_id = user_context["user_id"]
    active_org_id = user_context.get("active_org_id")
    
    # Set user_id and organization_id for permission checks
    request.user_id = user_id
    request.organization_id = active_org_id
    
    result = await handler_post_delete(request, db)
    
    # Invalidate feed cache for the poster (so deleted post is removed from their feed immediately)
    try:
        redis = await get_redis_client()
        if redis:
            # Invalidate all feed cache entries for this user (all pages/limits)
            # Pattern: social/feed:user_id={user_id}:hash=*
            await invalidate_cache_for_entities(
                keys=["social/feed", "social/posts/list"],
                invalidation_params={"user_id": user_id},
                redis=redis
            )
            logger.info(f"Invalidated feed cache for user_id={user_id} after post deletion")
    except Exception as e:
        logger.warning(f"Feed cache invalidation failed after post deletion: {e}")
    
    # Hybrid approach: Push to online users, invalidate cache for offline users.
    # Only notify followers when the ENTIRE post is deleted; media-only deletes
    # leave the post in place so followers should not remove it from their feed.
    try:
        post_fully_deleted = (
            result.data.get("post_deleted", False) if isinstance(result.data, dict)
            else getattr(result.data, "post_deleted", False)
        )
        if post_fully_deleted:
            # Push to followers in background (non-blocking).
            # notify_followers_post_deleted opens its own DB session so it is safe
            # to run after the request's session closes.
            asyncio.create_task(
                notify_followers_post_deleted(
                    user_id=user_id,
                    org_id=active_org_id,
                    post_uq_id=request.post_uq_id
                )
            )
            
            logger.info(
                f"Post deleted and push notification scheduled: "
                f"post_uq_id={request.post_uq_id}, user_id={user_id}, org_id={active_org_id}"
            )
    except Exception as e:
        # Don't fail the request if push fails
        logger.warning(f"Failed to schedule push notification: {e}")
    
    return result


# -----------------------------------------
# Feed Retrieval
# -----------------------------------------

@with_rate_limit(requests=100, window=60)  # 100 feed requests per minute
@social_router.get("/feed", summary="Get personalized user feed")
@with_cache(
    key="social/feed",
    invalidation_keys=["user_id"],
    ttl=180  # 3 minutes cache - short TTL for fresh feeds
)
async def get_feed(
    user_context: CurrentUserContext,
    db: DBSession,
    page: int = Query(0, ge=0, description="Page number (0-based indexing)"),
    limit: int = Query(20, ge=1, le=100, description="Number of posts per page")
):
    """
    Get personalized feed of posts for the logged-in user.
    
    **Feed Logic**:
    - Includes posts from users and organizations that the user follows
    - Includes the user's own posts
    - Only shows public posts (visibility=public)
    - Excludes deleted posts (is_deleted=false)
    - Ordered by created_at DESC (newest first)
    
    **Parameters**:
    - **page**: Page number for pagination (0-based, default: 0)
    - **limit**: Number of posts per page (1-100, default: 20)
    
    **Response Includes**:
    - Post content and metadata (tags, type, visibility)
    - Author details (name, username/slug, profile photo)
    - Engagement counts (likes, comments, reposts, views)
    - Media count for the post
    - user_liked: Whether the requesting user has liked this post
    - is_following_author: Whether the requesting user follows the post author
    - Pagination metadata (total posts, total pages)
    
    **Cache Strategy**:
    - Feed is cached for 3 minutes per user
    - Cache automatically refreshes after TTL expires
    - Cache invalidated when user creates/edits their own posts
    - Followers see new posts from followed entities when their cache expires (no aggressive invalidation)
    
    **Example Response**:
    ```json
    {
      "status": "SUCCESS",
      "message": "Feed retrieved successfully",
      "data": [
        {
          "post_uq_id": "abc123xyz",
          "post_id": 456,
          "author": {
            "entity_type": "USER",
            "entity_id": 789,
            "name": "John Doe",
            "username_or_slug": "johndoe",
            "profile_photo_url": "https://cdn.example.com/photos/johndoe.jpg"
          },
          "content": "Excited to announce our new trial!",
          "post_type": "trial_announcement",
          "visibility": "public",
          "tags": ["oncology", "phase3"],
          "like_count": 42,
          "comment_count": 15,
          "repost_count": 5,
          "view_count": 230,
          "is_edited": false,
          "edited_at": null,
          "created_at": "2024-01-15T10:30:00",
          "media_count": 2,
          "user_liked": true,
          "is_following_author": true
        }
      ],
      "pagination": {
        "page": 0,
        "limit": 20,
        "total": 156,
        "total_pages": 8
      }
    }
    ```
    """
    # User ID from auth context
    user_id = user_context["user_id"]
    
    request = FeedRequest(
        user_id=user_id,
        page=page,
        limit=limit
    )
    
    return await handler_feed_get(request, db)


# -----------------------------------------
# Post Engagement – Likes
# -----------------------------------------

@with_rate_limit(requests=60, window=60)
@social_router.post("/posts/like", summary="Like a post")
async def like_post(
    request: LikeRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Like a post. Prevents duplicate likes.

    - **post_uq_id**: Unique ID of the post to like

    Returns updated like count.
    """
    request.user_id = user_context["user_id"]
    result = await handler_post_like(request, db)

    if result.data:
        try:
            redis = await get_redis_client()
            if redis:
                await invalidate_cache_for_entities(
                    keys=["social/feed"],
                    invalidation_params={"user_id": request.user_id},
                    redis=redis
                )
        except Exception as e:
            logger.warning(f"Cache invalidation failed after like: {e}")

    return result


@with_rate_limit(requests=60, window=60)
@social_router.post("/posts/unlike", summary="Unlike a post")
async def unlike_post(
    request: UnlikeRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Remove a like from a post. Idempotent – returns success even if not previously liked.

    - **post_uq_id**: Unique ID of the post to unlike

    Returns updated like count.
    """
    request.user_id = user_context["user_id"]
    result = await handler_post_unlike(request, db)

    if result.data:
        try:
            redis = await get_redis_client()
            if redis:
                await invalidate_cache_for_entities(
                    keys=["social/feed"],
                    invalidation_params={"user_id": request.user_id},
                    redis=redis
                )
        except Exception as e:
            logger.warning(f"Cache invalidation failed after unlike: {e}")

    return result


# -----------------------------------------
# Post Engagement – Views
# -----------------------------------------

@with_rate_limit(requests=200, window=60)
@social_router.post("/posts/view", summary="Record a post view")
async def view_post(
    request: PostViewRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Increment the view count for a post. Called whenever a post is rendered in-view.

    - **post_uq_id**: Unique ID of the post being viewed

    Returns updated view count.
    """
    return await handler_post_view(request, db)


# -----------------------------------------
# Post Engagement – Reposts
# -----------------------------------------

@with_rate_limit(requests=20, window=60)
@social_router.post("/posts/repost", summary="Repost (quote-repost) a post")
async def repost_post(
    request: RepostRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Repost an existing post. Cannot repost a repost. Each user may repost a post once.

    - **post_uq_id**: Unique ID of the post to repost
    - **content**: Optional quote/comment added to the repost (max 10,000 chars)

    Poster identity follows the same rule as post creation:
    - If user has active_org_id → posts as organization
    - Otherwise → posts as user

    Returns the new repost's details and updated repost count on the original.
    """
    request.user_id = user_context["user_id"]
    request.org_id = user_context.get("active_org_id")
    result = await handler_post_repost(request, db)

    if result.data:
        try:
            redis = await get_redis_client()
            if redis:
                await invalidate_cache_for_entities(
                    keys=["social/feed", "social/posts/list"],
                    invalidation_params={"user_id": request.user_id},
                    redis=redis
                )
        except Exception as e:
            logger.warning(f"Cache invalidation failed after repost: {e}")

        # A repost creates a new post — notify reposter's followers in background
        try:
            asyncio.create_task(
                notify_followers_post_created(
                    user_id=request.user_id,
                    org_id=request.org_id,
                    post_data=result.data
                )
            )
        except Exception as e:
            logger.warning(f"Failed to schedule push notification after repost: {e}")

    return result


# -----------------------------------------
# Post Engagement – Status
# -----------------------------------------

@with_rate_limit(requests=100, window=60)
@social_router.post("/posts/engagement-status", summary="Get current user's engagement status for posts")
async def get_engagement_status(
    request: EngagementStatusRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Batch-fetch the current user's engagement status for one or more posts.

    Use this to determine which action buttons (like, repost) should render
    as active/filled vs inactive on the frontend.

    - **post_uq_ids**: List of post unique IDs to check (max 100)

    **Response**: A map of `post_uq_id → status` object with:
    - **user_liked**: Whether the current user has liked this post
    - **user_reposted**: Whether the current user has reposted this post

    Posts not found in the database are returned with all flags as `false`.

    **Example Response**:
    ```json
    {
      "status": "success",
      "message": "Engagement status retrieved",
      "data": {
        "1772656722560118560": {
          "post_uq_id": "1772656722560118560",
          "user_liked": true,
          "user_reposted": false
        }
      }
    }
    ```
    """
    request.user_id = user_context["user_id"]
    return await handler_engagement_status(request, db)


# -----------------------------------------
# Comments
# -----------------------------------------

@with_rate_limit(requests=30, window=60)
@social_router.post("/posts/comments/create", summary="Create a comment on a post")
async def create_comment(
    request: CommentCreateRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Add a comment or reply to a post.

    - **post_uq_id**: Unique ID of the post to comment on
    - **content**: Comment text (1–2,000 characters)
    - **parent_comment_id**: ID of the parent comment to reply to (null for top-level comments)

    Returns the created comment with metadata.
    """
    request.user_id = user_context["user_id"]
    result = await handler_comment_create(request, db)

    if result.data:
        try:
            redis = await get_redis_client()
            if redis:
                # Invalidate comment list for this post
                await invalidate_cache_for_entities(
                    keys=["social/posts/comments"],
                    invalidation_params={"post_uq_id": request.post_uq_id},
                    redis=redis
                )
                # Bust feed cache so updated comment_count is visible (consistent with likes)
                await invalidate_cache_for_entities(
                    keys=["social/feed"],
                    invalidation_params={"user_id": request.user_id},
                    redis=redis
                )
        except Exception as e:
            logger.warning(f"Cache invalidation failed after comment creation: {e}")

    return result


@with_rate_limit(requests=100, window=60)
@social_router.get("/posts/comments", summary="List comments on a post")
@with_cache(
    key="social/posts/comments",
    invalidation_keys=["post_uq_id"],
    ttl=60  # 1 minute – comments refresh quickly
)
async def list_comments(
    user_context: CurrentUserContext,
    db: DBSession,
    post_uq_id: str = Query(..., description="Unique ID of the post"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Number of top-level comments per page"),
    replies_limit: int = Query(3, ge=0, le=20, description="Max replies to inline per comment")
):
    """
    Get paginated comments for a post, with inline replies nested under each comment.

    - **post_uq_id**: Unique ID of the post
    - **page**: Page number (0-based, default 0)
    - **limit**: Top-level comments per page (1–100, default 20)
    - **replies_limit**: Max replies inlined per comment (0–20, default 3)

    Returns comments with author info, engagement counts, and nested replies.
    """
    request = CommentListRequest(
        post_uq_id=post_uq_id,
        page=page,
        limit=limit,
        replies_limit=replies_limit,
        requesting_user_id=user_context["user_id"]
    )
    return await handler_comment_list(request, db)


@with_rate_limit(requests=30, window=60)
@social_router.post("/posts/comments/delete", summary="Delete a comment")
async def delete_comment(
    request: CommentDeleteRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Soft-delete a comment.

    - **comment_id**: ID of the comment to delete

    Permissions:
    - Comment author can delete their own comment
    - Kitsa admin can delete any comment

    Decrements post.comment_count (and parent reply_count if applicable).
    """
    request.user_id = user_context["user_id"]
    # Populate admin flag from user_context if available
    request.is_admin = user_context.get("is_admin", False)
    result = await handler_comment_delete(request, db)

    if result.data and result.data.get("post_uq_id"):
        try:
            redis = await get_redis_client()
            if redis:
                # Invalidate comment list for this post
                await invalidate_cache_for_entities(
                    keys=["social/posts/comments"],
                    invalidation_params={"post_uq_id": result.data["post_uq_id"]},
                    redis=redis
                )
                # Bust feed cache so updated comment_count is visible (consistent with likes)
                await invalidate_cache_for_entities(
                    keys=["social/feed"],
                    invalidation_params={"user_id": request.user_id},
                    redis=redis
                )
        except Exception as e:
            logger.warning(f"Cache invalidation failed after comment deletion: {e}")

    return result


# -----------------------------------------
# Bookmarks
# -----------------------------------------

@with_rate_limit(requests=60, window=60)
@social_router.post("/posts/{post_uq_id}/bookmarks", summary="Bookmark a post")
async def bookmark_post(
    post_uq_id: str,
    request: BookmarkCreateRequest,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Save a post to the current user's bookmarks.

    - **post_uq_id**: Unique ID of the post to bookmark
    - **collection**: Optional label to organise bookmarks (e.g. "Read later", "Research")

    Returns the created bookmark ID and collection.
    """
    request.post_uq_id = post_uq_id
    request.user_id = user_context["user_id"]
    return await handler_bookmark_create(request, db)


@with_rate_limit(requests=60, window=60)
@social_router.delete("/posts/{post_uq_id}/bookmarks", summary="Remove a bookmark")
async def unbookmark_post(
    post_uq_id: str,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Remove a post from the current user's bookmarks. Idempotent – returns success even if not bookmarked.

    - **post_uq_id**: Unique ID of the post to unbookmark
    """
    request = BookmarkDeleteRequest(
        post_uq_id=post_uq_id,
        user_id=user_context["user_id"]
    )
    return await handler_bookmark_delete(request, db)


@with_rate_limit(requests=60, window=60)
@social_router.get("/posts/bookmarks", summary="List bookmarked posts")
async def list_bookmarks(
    user_context: CurrentUserContext,
    db: DBSession,
    tags: Optional[List[str]] = Query(None, description="Filter by tag(s) — can be specified multiple times (omit for all bookmarks)"),
    page: int = Query(0, ge=0, description="Page number (0-based)"),
    limit: int = Query(20, ge=1, le=100, description="Number of bookmarks per page")
):
    """
    Get the current user's bookmarked posts, newest bookmark first.

    - **tags**: Filter to bookmarks that carry these tag(s) — repeat the param for multiple values (optional)
    - **page**: Page number (0-based, default 0)
    - **limit**: Posts per page (1–100, default 20)

    Returns paginated bookmarked posts with full post details, author info, and media.
    Deleted posts are silently excluded from results.
    """
    request = BookmarkListRequest(
        user_id=user_context["user_id"],
        tags=tags,
        page=page,
        limit=limit
    )
    return await handler_bookmark_list(request, db)


# -----------------------------------------
# Post Templates (public read)
# -----------------------------------------

@with_rate_limit(requests=120, window=60)
@social_router.get("/post-templates", summary="List active post templates")
@with_cache(
    key="social/post-templates",
    invalidation_keys=[],
    ttl=300  # 5 minutes — templates change infrequently
)
async def list_post_templates(
    user_context: CurrentUserContext,
    db: DBSession,
):
    """
    Return all active post templates.

    Called by the frontend **Create Post** modal to populate the
    `TemplateTypeSelector` with the dynamically-defined post types.

    Templates are ordered by name.  Only `is_active=True` templates are
    returned (inactive / soft-deleted templates are hidden).

    **Response** — array of template objects, each containing:
    - `template_uq_id`: unique identifier
    - `name`, `slug`, `description`, `icon`
    - `activeClass`, `inactiveClass`: Tailwind button-style hints
    - `blocks`: ordered array of `PostBlockDefinition` objects
    - `is_system`, `is_active`
    - `created_at`, `updated_at`

    **Cache**: 5-minute TTL, invalidated by admin template mutations.
    """
    return await handler_list_active_templates(db)


@with_rate_limit(requests=120, window=60)
@social_router.get("/post-templates/{id_or_slug}", summary="Get a single post template")
@with_cache(
    key="social/post-templates/detail",
    invalidation_keys=["id_or_slug"],
    ttl=300
)
async def get_post_template(
    id_or_slug: str,
    user_context: CurrentUserContext,
    db: DBSession,
):
    """
    Fetch a single active post template by its `template_uq_id` or `slug`.

    Used by the frontend when re-opening an edit modal to restore the template
    that was used when the post was created.

    Returns 404 if the template is not found, deleted, or inactive.
    """
    return await handler_get_active_template(id_or_slug, db)
