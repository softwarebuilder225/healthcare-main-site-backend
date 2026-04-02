"""
Handler for fetching the current user's engagement status on one or more posts.

Returns per-post flags:
  - user_liked     : user has an active Like record for the post
  - user_reposted  : user has an active repost (post_type=REPOST) for the post

Designed for batch use: supply up to 100 post_uq_ids in one call.
Used by the feed, post detail view, and profile pages so the frontend can
render the correct active/inactive state on action buttons.
"""
import logging
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, and_, tuple_
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Like
from common.sqlalchemy_models.social.enums import PostType

logger = logging.getLogger(__name__)

MAX_POST_IDS = 100


class EngagementStatusRequest(BaseModel):
    """Request model for batch engagement status lookup"""
    post_uq_ids: List[str] = Field(
        ...,
        description="List of post unique IDs to check (max 100)",
        min_length=1,
        max_length=MAX_POST_IDS
    )

    # Server-side field (populated from user_context)
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")

    @field_validator("post_uq_ids")
    @classmethod
    def deduplicate(cls, v):
        # Remove duplicates while preserving order
        seen = set()
        return [x for x in v if not (x in seen or seen.add(x))]

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_ids": ["1772656722560118560", "1772656722560118561"]
            }
        }
    }


class PostEngagementStatus(BaseModel):
    """Engagement status of the current user for a single post"""
    post_uq_id: str
    user_liked: bool
    user_reposted: bool


async def handler(request: EngagementStatusRequest, db: DBSession):
    """
    Batch-fetch the current user's engagement status for a list of posts.

    Logic:
    1. Resolve post_uq_ids → post IDs (single query)
    2. Check Likes table for the user across all post IDs (single query)
    3. Check Posts table for REPOST records by the user (single query)
    4. Build per-post status map and return
    """
    try:
        # Step 1: Resolve post_uq_ids → (post_uq_id, post_id) map
        posts_query = select(Post.id, Post.post_uq_id).where(
            and_(
                Post.post_uq_id.in_(request.post_uq_ids),
                Post.is_deleted == False
            )
        )
        posts_result = await db.execute(posts_query)
        post_rows = posts_result.all()

        # Map: post_uq_id → post_id and reverse
        uq_to_id: Dict[str, int] = {row.post_uq_id: row.id for row in post_rows}
        id_to_uq: Dict[int, str] = {row.id: row.post_uq_id for row in post_rows}
        post_ids = list(uq_to_id.values())

        if not post_ids:
            # None of the provided IDs exist – return all as false
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Engagement status retrieved",
                data={
                    uq_id: PostEngagementStatus(
                        post_uq_id=uq_id,
                        user_liked=False,
                        user_reposted=False,
                    ).model_dump()
                    for uq_id in request.post_uq_ids
                }
            )

        # Step 2: Liked post IDs for this user
        likes_query = select(Like.post_id).where(
            and_(
                Like.user_id == request.user_id,
                Like.post_id.in_(post_ids)
            )
        )
        likes_result = await db.execute(likes_query)
        liked_post_ids = set(likes_result.scalars().all())

        # Step 3: Reposted post IDs for this user
        # A repost is a Post row where post_type=REPOST, user_id=requester,
        # parent_post_id is one of the resolved post_ids, and not deleted.
        reposts_query = select(Post.parent_post_id).where(
            and_(
                Post.user_id == request.user_id,
                Post.post_type == PostType.REPOST,
                Post.parent_post_id.in_(post_ids),
                Post.is_deleted == False
            )
        )
        reposts_result = await db.execute(reposts_query)
        reposted_post_ids = set(reposts_result.scalars().all())

        # Step 4: Build response map (include all requested IDs, even if not found in DB)
        status_map: Dict[str, Any] = {}
        for uq_id in request.post_uq_ids:
            post_id = uq_to_id.get(uq_id)
            status_map[uq_id] = PostEngagementStatus(
                post_uq_id=uq_id,
                user_liked=post_id in liked_post_ids if post_id else False,
                user_reposted=post_id in reposted_post_ids if post_id else False,
            ).model_dump()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Engagement status retrieved",
            data=status_map
        )

    except SQLAlchemyError as e:
        logger.error(f"Database error fetching engagement status: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve engagement status",
            data=None
        )
    except Exception as e:
        logger.error(f"Unexpected error fetching engagement status: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: check engagement status for two posts as user 41
    request = EngagementStatusRequest(
        post_uq_ids=[
            "1772656722560118560",  # Replace with real post_uq_ids from dev DB
            "1772656722560118561",
        ],
        user_id=41
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
