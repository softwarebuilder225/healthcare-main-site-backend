"""
Handler for reposting a post.
Creates a new Post with post_type=REPOST and parent_post_id pointing to the original.
Atomically increments repost_count on the original post.
"""
import logging
import time
import random
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post
from common.sqlalchemy_models.social.enums import PostType, VisibilityType

logger = logging.getLogger(__name__)


def _generate_post_id() -> str:
    """Generate a Twitter-style numeric ID string"""
    timestamp_ms = int(time.time() * 1000)
    random_suffix = random.randint(0, 999999)
    return f"{timestamp_ms}{random_suffix:06d}"


class RepostRequest(BaseModel):
    """Request model for reposting a post"""
    post_uq_id: str = Field(..., description="Unique ID of the post to repost")
    content: Optional[str] = Field(
        None,
        description="Optional comment/quote added to the repost (max 10,000 chars)",
        max_length=10000
    )

    # Server-side fields (populated from user_context)
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")
    org_id: Optional[int] = Field(default=None, description="Org ID if posting as org (derived from user_context)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560",
                "content": "Great insight worth sharing!"
            }
        }
    }


async def handler(request: RepostRequest, db: DBSession):
    """
    Repost (quote-repost) a post.

    Logic:
    1. Resolve parent post_uq_id → post row (validates existence, not deleted)
    2. Prevent self-repost of own reposts (original post must not itself be a repost)
    3. Create new Post with post_type=REPOST, parent_post_id=original.id
    4. Atomically increment original post's repost_count
    """
    try:
        # Step 1: Resolve original post
        original_query = select(Post).where(
            and_(
                Post.post_uq_id == request.post_uq_id,
                Post.is_deleted == False
            )
        )
        original_result = await db.execute(original_query)
        original_post = original_result.scalar_one_or_none()

        if not original_post:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Original post not found",
                data=None
            )

        # If the target is itself a repost, transparently resolve to the root original post
        if original_post.post_type == PostType.REPOST and original_post.parent_post_id:
            root_query = select(Post).where(
                and_(
                    Post.id == original_post.parent_post_id,
                    Post.is_deleted == False
                )
            )
            root_result = await db.execute(root_query)
            root_post = root_result.scalar_one_or_none()

            if not root_post:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Original post not found",
                    data=None
                )

            original_post = root_post

        # Step 2: Check user hasn't already reposted this post
        existing_repost_query = select(Post).where(
            and_(
                Post.user_id == request.user_id,
                Post.parent_post_id == original_post.id,
                Post.post_type == PostType.REPOST,
                Post.is_deleted == False
            )
        )
        existing_result = await db.execute(existing_repost_query)
        if existing_result.scalar_one_or_none():
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You have already reposted this post",
                data=None
            )

        # Step 3: Create repost
        # content mirrors the original post exactly so the UI can display it unchanged.
        # The optional user quote/comment is stored in post_metadata["quote"] to keep
        # it separate from the original content.
        repost_metadata = {}
        if request.content:
            repost_metadata["quote"] = request.content

        new_repost = Post(
            post_uq_id=_generate_post_id(),
            user_id=request.user_id,
            organization_id=request.org_id,
            parent_post_id=original_post.id,
            content=original_post.content,  # carry the original content verbatim
            post_type=PostType.REPOST,
            visibility=VisibilityType.PUBLIC,
            tags=original_post.tags or [],
            post_metadata=repost_metadata,
            like_count=0,
            comment_count=0,
            repost_count=0,
            view_count=0,
            is_edited=False,
            is_deleted=False
        )
        db.add(new_repost)

        # Step 4: Increment original post's repost_count
        await db.execute(
            update(Post)
            .where(Post.id == original_post.id)
            .values(repost_count=Post.repost_count + 1)
        )

        await db.commit()
        await db.refresh(new_repost)
        await db.refresh(original_post)

        logger.info(
            f"User {request.user_id} reposted post {request.post_uq_id} "
            f"as {new_repost.post_uq_id}"
        )
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post reposted successfully",
            data={
                "repost_uq_id": new_repost.post_uq_id,
                "original_post_uq_id": original_post.post_uq_id,
                "repost_count": original_post.repost_count,
                "content": new_repost.content,
                "quote": repost_metadata.get("quote"),
                "created_at": new_repost.created_at.isoformat() if new_repost.created_at else None
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error reposting: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to repost due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error reposting: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: User 41 reposts a post with an optional quote comment
    request = RepostRequest(
        post_uq_id="1772656722560118560",  # Replace with a real post_uq_id from dev DB
        content="Great insight worth sharing!",
        user_id=41,
        org_id=None
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
