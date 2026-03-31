"""
Handler for unliking a post.
Removes the Like record and atomically decrements like_count on the post.
"""
import logging
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, update, delete
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Like

logger = logging.getLogger(__name__)


class UnlikeRequest(BaseModel):
    """Request model for unliking a post"""
    post_uq_id: str = Field(..., description="Unique ID of the post to unlike")

    # Server-side field (populated from user_context)
    user_id: int = Field(default=None, description="User ID (derived from user_context)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560"
            }
        }
    }


async def handler(request: UnlikeRequest, db: DBSession):
    """
    Unlike a post.

    Logic:
    1. Resolve post_uq_id → post row (validates post exists and is not deleted)
    2. Verify the like exists (idempotent - return success if not found)
    3. Delete Like record
    4. Atomically decrement post.like_count (floor at 0)
    """
    try:
        # Step 1: Resolve post
        post_query = select(Post).where(
            and_(
                Post.post_uq_id == request.post_uq_id,
                Post.is_deleted == False
            )
        )
        post_result = await db.execute(post_query)
        post = post_result.scalar_one_or_none()

        if not post:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Post not found",
                data=None
            )

        # Step 2: Find existing like
        existing_like_query = select(Like).where(
            and_(
                Like.user_id == request.user_id,
                Like.post_id == post.id
            )
        )
        existing_result = await db.execute(existing_like_query)
        existing_like = existing_result.scalar_one_or_none()

        if not existing_like:
            # Idempotent – already not liked
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Post was not liked",
                data={"post_uq_id": request.post_uq_id, "like_count": post.like_count}
            )

        # Step 3: Delete Like record
        await db.execute(
            delete(Like).where(
                and_(
                    Like.user_id == request.user_id,
                    Like.post_id == post.id
                )
            )
        )

        # Step 4: Decrement like_count (floor at 0)
        await db.execute(
            update(Post)
            .where(Post.id == post.id)
            .values(like_count=Post.like_count - 1 if post.like_count > 0 else 0)
        )

        await db.commit()
        await db.refresh(post)

        logger.info(f"User {request.user_id} unliked post {request.post_uq_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post unliked successfully",
            data={
                "post_uq_id": request.post_uq_id,
                "like_count": post.like_count
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error unliking post: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to unlike post due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error unliking post: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: User 41 unlikes a post
    request = UnlikeRequest(
        post_uq_id="1772656722560118560",  # Replace with a real post_uq_id from dev DB
        user_id=41
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
