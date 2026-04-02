"""
Handler for creating a comment on a post.
Supports top-level comments and threaded replies (via parent_comment_id).
Atomically increments comment_count on the post (and reply_count on the parent comment).
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, update
from sqlalchemy.exc import SQLAlchemyError
from better_profanity import profanity

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, Comment
from common.sqlalchemy_models.social.enums import CommentStatus

logger = logging.getLogger(__name__)


class CommentCreateRequest(BaseModel):
    """Request model for creating a comment"""
    post_uq_id: str = Field(..., description="Unique ID of the post to comment on")
    content: str = Field(..., description="Comment text (1–2,000 characters)", min_length=1, max_length=2000)
    parent_comment_id: Optional[int] = Field(
        None,
        description="ID of the parent comment when creating a reply (null for top-level comments)"
    )

    # Server-side field (populated from user_context)
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "post_uq_id": "1772656722560118560",
                "content": "This is a great post!",
                "parent_comment_id": None
            }
        }
    }


async def handler(request: CommentCreateRequest, db: DBSession):
    """
    Create a comment on a post.

    Logic:
    1. Resolve post_uq_id → post (validates existence)
    2. If parent_comment_id provided, validate the parent comment exists on this post
    3. Profanity-filter the content
    4. Insert Comment record
    5. Increment post.comment_count (and parent_comment.reply_count if a reply)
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

        # Step 2: Validate parent comment if this is a reply
        parent_comment = None
        if request.parent_comment_id is not None:
            parent_query = select(Comment).where(
                and_(
                    Comment.id == request.parent_comment_id,
                    Comment.post_id == post.id,
                    Comment.is_deleted == False
                )
            )
            parent_result = await db.execute(parent_query)
            parent_comment = parent_result.scalar_one_or_none()

            if not parent_comment:
                return StandardResponse(
                    status=ResponseStatus.ERROR,
                    message="Parent comment not found on this post",
                    data=None
                )

        # Step 3: Profanity filter
        cleaned_content = profanity.censor(request.content)

        # Step 4: Create Comment record
        new_comment = Comment(
            post_id=post.id,
            user_id=request.user_id,
            parent_comment_id=request.parent_comment_id,
            content=cleaned_content,
            like_count=0,
            reply_count=0,
            status=CommentStatus.ACTIVE,
            is_edited=False,
            is_deleted=False
        )
        db.add(new_comment)

        # Step 5: Increment post.comment_count
        await db.execute(
            update(Post)
            .where(Post.id == post.id)
            .values(comment_count=Post.comment_count + 1)
        )

        # If this is a reply, also increment parent comment's reply_count
        if parent_comment:
            await db.execute(
                update(Comment)
                .where(Comment.id == parent_comment.id)
                .values(reply_count=Comment.reply_count + 1)
            )

        await db.commit()
        await db.refresh(new_comment)
        await db.refresh(post)

        logger.info(
            f"User {request.user_id} commented on post {request.post_uq_id} "
            f"(comment_id={new_comment.id}, parent_comment_id={request.parent_comment_id})"
        )
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Comment created successfully",
            data={
                "comment_id": new_comment.id,
                "post_uq_id": request.post_uq_id,
                "user_id": new_comment.user_id,
                "parent_comment_id": new_comment.parent_comment_id,
                "content": new_comment.content,
                "like_count": new_comment.like_count,
                "reply_count": new_comment.reply_count,
                "status": new_comment.status.value,
                "is_edited": new_comment.is_edited,
                "created_at": new_comment.created_at.isoformat() if new_comment.created_at else None,
                "post_comment_count": post.comment_count
            }
        )

    except SQLAlchemyError as e:
        await db.rollback()
        logger.error(f"Database error creating comment: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="Failed to create comment due to a database error",
            data=None
        )
    except Exception as e:
        await db.rollback()
        logger.error(f"Unexpected error creating comment: {e}")
        return StandardResponse(
            status=ResponseStatus.ERROR,
            message="An unexpected error occurred",
            data=None
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    # Test case 1: Top-level comment
    request = CommentCreateRequest(
        post_uq_id="1772656722560118560",  # Replace with a real post_uq_id from dev DB
        content="This is a great post!",
        parent_comment_id=None,
        user_id=41
    )

    result = test_handler(handler, request, stage='dev')
    print(result)

    # Test case 2: Reply to an existing comment (replace parent_comment_id)
    # request = CommentCreateRequest(
    #     post_uq_id="1772656722560118560",
    #     content="I agree with this reply!",
    #     parent_comment_id=42,  # Replace with a real comment ID from dev DB
    #     user_id=41
    # )
    # result = test_handler(handler, request, stage='dev')
    # print(result)
