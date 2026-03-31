"""
Handler for removing a bookmark from a post.
Idempotent – returns success even if the bookmark does not exist.
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, delete
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Bookmark

logger = logging.getLogger(__name__)


class BookmarkDeleteRequest(BaseModel):
    """Request model for removing a bookmark"""
    post_uq_id: Optional[str] = Field(None, description="Unique ID of the post to unbookmark")

    # Server-side field (populated from user_context)
    user_id: int = Field(default=None, description="User ID (derived from user_context)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560"
            }
        }
    }


async def handler(request: BookmarkDeleteRequest, db: DBSession):
    """
    Remove a bookmark from a post.

    Logic:
    1. Resolve post_uq_id → post row (validates post exists and is not deleted)
    2. Check bookmark exists (idempotent – return success if not found)
    3. Delete Bookmark record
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

        # Step 2: Check bookmark exists
        existing_query = select(Bookmark).where(
            and_(
                Bookmark.user_id == request.user_id,
                Bookmark.post_id == post.id
            )
        )
        existing_result = await db.execute(existing_query)
        if not existing_result.scalar_one_or_none():
            # Idempotent – already not bookmarked
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Post was not bookmarked",
                data={"post_uq_id": request.post_uq_id}
            )

        # Step 3: Delete Bookmark record
        await db.execute(
            delete(Bookmark).where(
                and_(
                    Bookmark.user_id == request.user_id,
                    Bookmark.post_id == post.id
                )
            )
        )
        await db.commit()

        logger.info(f"User {request.user_id} removed bookmark from post {request.post_uq_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Bookmark removed successfully",
            data={"post_uq_id": request.post_uq_id}
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error removing bookmark: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to remove bookmark due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error removing bookmark: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = BookmarkDeleteRequest(
        post_uq_id="1772656722560118560",
        user_id=41
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
