"""
Handler for listing comments on a post.
Supports paginated top-level comments. Replies are returned nested under each comment.
"""
import logging
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func, desc
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Comment
from common.sqlalchemy_models.user.user import User
from common.utils.config_settings import get_settings
from common.utils.pagination import get_pagination_dict

logger = logging.getLogger(__name__)
settings = get_settings()


class CommentListRequest(BaseModel):
    """Request model for listing comments"""
    post_uq_id: str = Field(..., description="Unique ID of the post")
    page: int = Field(0, ge=0, description="Page number (0-based)")
    limit: int = Field(20, ge=1, le=100, description="Number of top-level comments per page")
    replies_limit: int = Field(3, ge=0, le=20, description="Max number of replies to inline per comment")

    # Server-side field
    requesting_user_id: Optional[int] = Field(default=None, description="Requesting user ID (from user_context)")


def _build_comment_dict(comment: Comment, author_map: Dict[int, Any], replies: List[Dict] = None) -> Dict:
    """Build a serialisable comment dictionary."""
    author = author_map.get(comment.user_id, {})
    return {
        "comment_id": comment.id,
        "user_id": comment.user_id,
        "author_name": author.get("name"),
        "author_photo_url": author.get("profile_photo_thumbnail_url"),
        "parent_comment_id": comment.parent_comment_id,
        "content": comment.content,
        "like_count": comment.like_count,
        "reply_count": comment.reply_count,
        "is_edited": comment.is_edited,
        "edited_at": comment.edited_at.isoformat() if comment.edited_at else None,
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
        "replies": replies or []
    }


async def handler(request: CommentListRequest, db: DBSession):
    """
    List comments for a post with nested replies.

    Logic:
    1. Resolve post_uq_id → post
    2. Count total top-level comments (for pagination)
    3. Fetch paginated top-level comments (parent_comment_id IS NULL), newest first
    4. Fetch inline replies for each top-level comment (up to replies_limit)
    5. Batch-load author info for all comments
    """
    try:
        # Step 1: Resolve post
        post_query = select(Post.id, Post.comment_count).where(
            and_(
                Post.post_uq_id == request.post_uq_id,
                Post.is_deleted == False
            )
        )
        post_result = await db.execute(post_query)
        post_row = post_result.one_or_none()

        if not post_row:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Post not found",
                data=None
            )

        post_id, post_comment_count = post_row

        # Step 2: Count top-level comments
        count_query = select(func.count(Comment.id)).where(
            and_(
                Comment.post_id == post_id,
                Comment.parent_comment_id.is_(None),
                Comment.is_deleted == False
            )
        )
        count_result = await db.execute(count_query)
        total_top_level = count_result.scalar_one()

        # Step 3: Fetch paginated top-level comments
        offset = request.page * request.limit
        top_level_query = (
            select(Comment)
            .where(
                and_(
                    Comment.post_id == post_id,
                    Comment.parent_comment_id.is_(None),
                    Comment.is_deleted == False
                )
            )
            .order_by(desc(Comment.created_at))
            .offset(offset)
            .limit(request.limit)
        )
        top_level_result = await db.execute(top_level_query)
        top_level_comments = top_level_result.scalars().all()

        if not top_level_comments:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Comments retrieved successfully",
                data={
                    "comments": [],
                    "post_uq_id": request.post_uq_id,
                    "post_comment_count": post_comment_count,
                    "pagination": get_pagination_dict(total_top_level, request.page, request.limit)
                }
            )

        top_level_ids = [c.id for c in top_level_comments]

        # Step 4: Fetch inline replies for each top-level comment
        replies_map: Dict[int, List[Comment]] = {cid: [] for cid in top_level_ids}
        if request.replies_limit > 0:
            # Fetch up to replies_limit replies per parent using a lateral-style approach
            # For simplicity, fetch all replies for the top-level batch and slice in Python
            replies_query = (
                select(Comment)
                .where(
                    and_(
                        Comment.parent_comment_id.in_(top_level_ids),
                        Comment.is_deleted == False
                    )
                )
                .order_by(Comment.parent_comment_id, Comment.created_at)
            )
            replies_result = await db.execute(replies_query)
            all_replies = replies_result.scalars().all()

            for reply in all_replies:
                bucket = replies_map.get(reply.parent_comment_id)
                if bucket is not None and len(bucket) < request.replies_limit:
                    bucket.append(reply)

        # Step 5: Batch-load author info
        all_user_ids = set(c.user_id for c in top_level_comments)
        for replies in replies_map.values():
            for r in replies:
                all_user_ids.add(r.user_id)

        users_query = select(User).where(User.id.in_(list(all_user_ids)))
        users_result = await db.execute(users_query)
        users = users_result.scalars().all()

        author_map: Dict[int, Any] = {}
        for user in users:
            author_map[user.id] = {
                "name": user.name,
                "profile_photo_thumbnail_url": (
                    settings.s3_key_to_datastore_url(user.profile_photo_thumbnail_url)
                    if user.profile_photo_thumbnail_url else None
                )
            }

        # Build response
        comments_out = []
        for comment in top_level_comments:
            reply_dicts = [
                _build_comment_dict(r, author_map) for r in replies_map.get(comment.id, [])
            ]
            comments_out.append(_build_comment_dict(comment, author_map, reply_dicts))

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Comments retrieved successfully",
            data={
                "comments": comments_out,
                "post_uq_id": request.post_uq_id,
                "post_comment_count": post_comment_count,
                "pagination": get_pagination_dict(total_top_level, request.page, request.limit)
            }
        )

    except SQLAlchemyError as e:
        logger.error(f"Database error listing comments: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to retrieve comments due to a database error",
            data=None
        )
    except Exception as e:
        logger.error(f"Unexpected error listing comments: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: List first page of comments with up to 3 inline replies each
    request = CommentListRequest(
        post_uq_id="1772656722560118560",  # Replace with a real post_uq_id from dev DB
        page=0,
        limit=20,
        replies_limit=3,
        requesting_user_id=1
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
