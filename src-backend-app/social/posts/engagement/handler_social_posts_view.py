"""
Handler for recording a post view.
Atomically increments view_count on the post.
Idempotent – multiple views from the same user are all counted (no dedup).
"""
import logging
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post

logger = logging.getLogger(__name__)


class PostViewRequest(BaseModel):
    """Request model for recording a post view"""
    post_uq_id: str = Field(..., description="Unique ID of the post being viewed")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560"
            }
        }
    }


async def handler(request: PostViewRequest, db: DBSession):
    """
    Increment view count on a post.

    Logic:
    1. Resolve post_uq_id → post (validates existence)
    2. Atomically increment view_count
    """
    try:
        # Step 1: Resolve post (minimal columns for performance)
        post_query = select(Post.id, Post.view_count).where(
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

        post_id, current_view_count = post_row

        # Step 2: Atomically increment view_count
        await db.execute(
            update(Post)
            .where(Post.id == post_id)
            .values(view_count=Post.view_count + 1)
        )

        await db.commit()

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="View recorded",
            data={
                "post_uq_id": request.post_uq_id,
                "view_count": current_view_count + 1
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error recording view: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to record view",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error recording view: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: Record a view on a post
    request = PostViewRequest(
        post_uq_id="1772656722560118560"  # Replace with a real post_uq_id from dev DB
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
