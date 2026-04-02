"""
Handler for deleting a comment.
Soft-deletes the comment and decrements comment_count on the post.
If the comment is a reply, also decrements the parent comment's reply_count.
"""
import logging
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, update
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Comment
from common.sqlalchemy_models.social.enums import CommentStatus

logger = logging.getLogger(__name__)


class CommentDeleteRequest(BaseModel):
    """Request model for deleting a comment"""
    comment_id: int = Field(..., description="ID of the comment to delete")

    # Server-side fields (populated from user_context)
    user_id: int = Field(default=None, description="Requesting user ID (derived from user_context)")
    is_admin: bool = Field(default=False, description="Whether the user is a Kitsa admin")

    model_config = {
        "json_schema_extra": {
            "example": {
                "comment_id": 123
            }
        }
    }


async def handler(request: CommentDeleteRequest, db: DBSession):
    """
    Soft-delete a comment.

    Permissions:
    - Comment author can delete their own comment
    - Kitsa admin can delete any comment

    Logic:
    1. Fetch the comment (validate existence)
    2. Verify ownership or admin privilege
    3. Soft-delete the comment (is_deleted=True, status=DELETED)
    4. Decrement post.comment_count
    5. If it's a reply, decrement parent_comment.reply_count
    """
    try:
        # Step 1: Fetch comment with its post
        comment_query = select(Comment).where(
            and_(
                Comment.id == request.comment_id,
                Comment.is_deleted == False
            )
        )
        comment_result = await db.execute(comment_query)
        comment = comment_result.scalar_one_or_none()

        if not comment:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="Comment not found",
                data=None
            )

        # Step 2: Permission check
        if comment.user_id != request.user_id and not request.is_admin:
            return StandardResponse(
                status=ResponseStatus.ERROR,
                message="You do not have permission to delete this comment",
                data=None
            )

        now = datetime.now(timezone.utc)

        # Step 3: Soft-delete the comment
        await db.execute(
            update(Comment)
            .where(Comment.id == request.comment_id)
            .values(
                is_deleted=True,
                deleted_at=now,
                status=CommentStatus.DELETED
            )
        )

        # Step 4: Decrement post.comment_count
        post_query = select(Post).where(Post.id == comment.post_id)
        post_result = await db.execute(post_query)
        post = post_result.scalar_one_or_none()

        if post:
            await db.execute(
                update(Post)
                .where(Post.id == post.id)
                .values(comment_count=Post.comment_count - 1 if post.comment_count > 0 else 0)
            )

        # Step 5: Decrement parent_comment.reply_count if this is a reply
        if comment.parent_comment_id is not None:
            parent_query = select(Comment).where(
                and_(
                    Comment.id == comment.parent_comment_id,
                    Comment.is_deleted == False
                )
            )
            parent_result = await db.execute(parent_query)
            parent_comment = parent_result.scalar_one_or_none()

            if parent_comment:
                await db.execute(
                    update(Comment)
                    .where(Comment.id == parent_comment.id)
                    .values(reply_count=Comment.reply_count - 1 if parent_comment.reply_count > 0 else 0)
                )

        await db.commit()

        logger.info(f"User {request.user_id} deleted comment {request.comment_id}")
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Comment deleted successfully",
            data={
                "comment_id": request.comment_id,
                "post_uq_id": post.post_uq_id if post else None,
                "deleted_at": now.isoformat()
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error deleting comment: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to delete comment due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error deleting comment: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case: User 41 deletes their own comment
    request = CommentDeleteRequest(
        comment_id=42,  # Replace with a real comment ID from dev DB
        user_id=41,
        is_admin=False
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
