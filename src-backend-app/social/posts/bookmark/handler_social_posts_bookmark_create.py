"""
Handler for bookmarking a post.
Prevents duplicate bookmarks via the unique constraint on (user_id, post_id).
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Bookmark

logger = logging.getLogger(__name__)


class BookmarkCreateRequest(BaseModel):
    """Request model for bookmarking a post"""
    post_uq_id: Optional[str] = Field(None, description="Unique ID of the post to bookmark")
    collection: Optional[str] = Field(None, max_length=100, description="Optional collection/label to organise bookmarks")

    # Server-side field (populated from user_context)
    user_id: int = Field(default=None, description="User ID (derived from user_context)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560",
                "collection": "Read later"
            }
        }
    }


async def handler(request: BookmarkCreateRequest, db: DBSession):
    """
    Bookmark a post.

    Logic:
    1. Resolve post_uq_id → post row (validates post exists and is not deleted)
    2. Prevent duplicate bookmark
    3. Insert Bookmark record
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

        # Step 2: Prevent duplicate bookmark
        existing_query = select(Bookmark).where(
            and_(
                Bookmark.user_id == request.user_id,
                Bookmark.post_id == post.id
            )
        )
        existing_result = await db.execute(existing_query)
        if existing_result.scalar_one_or_none():
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You have already bookmarked this post",
                data={"post_uq_id": request.post_uq_id}
            )

        # Step 3: Insert Bookmark record
        new_bookmark = Bookmark(
            user_id=request.user_id,
            post_id=post.id,
            collection=request.collection
        )
        db.add(new_bookmark)
        await db.commit()
        await db.refresh(new_bookmark)

        logger.info(f"User {request.user_id} bookmarked post {request.post_uq_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post bookmarked successfully",
            data={
                "bookmark_id": new_bookmark.id,
                "post_uq_id": request.post_uq_id,
                "collection": new_bookmark.collection
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error bookmarking post: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to bookmark post due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error bookmarking post: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = BookmarkCreateRequest(
        post_uq_id="1772656722560118560",
        collection="Read later",
        user_id=41
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
