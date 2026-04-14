"""
Handler for listing a user's bookmarked posts.

PERFORMANCE OPTIMIZATIONS:
- Batched media and like queries for all posts at once (no N+1)
- Batched user/organization lookups
- Window function for total count in a single query
"""
import logging
from typing import Optional, List
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, desc, func
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, PostMedia, Like, Bookmark
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class BookmarkListRequest(BaseModel):
    """Request model for listing bookmarked posts"""
    user_id: int = Field(..., description="User ID (derived from user_context)")
    tags: Optional[List[str]] = Field(None, description="Filter by tag name (omit for all bookmarks)")
    page: int = Field(0, ge=0, description="Page number (0-based)")
    limit: int = Field(20, ge=1, le=100, description="Number of bookmarks per page")


class BookmarkAuthorInfo(BaseModel):
    entity_type: str
    entity_id: int
    name: str
    username_or_slug: str
    profile_photo_url: Optional[str]


class BookmarkMediaInfo(BaseModel):
    media_id: int
    media_type: str
    filename: Optional[str]
    original_url: str
    thumbnail_url: Optional[str]
    medium_url: Optional[str]
    alt_text: Optional[str]
    media_order: int
    file_size: Optional[int]
    mime_type: Optional[str]
    width: Optional[int]
    height: Optional[int]
    duration: Optional[int]


class BookmarkedPostResponse(BaseModel):
    bookmark_id: int
    bookmarked_at: str
    post_uq_id: str
    post_id: int
    author: BookmarkAuthorInfo
    content: str
    post_type: str
    visibility: str
    tags: List[str]
    like_count: int
    comment_count: int
    repost_count: int
    view_count: int
    is_edited: bool
    edited_at: Optional[str]
    created_at: str
    media_count: int
    media: List[BookmarkMediaInfo]
    user_liked: bool
    parent_post_id: Optional[int]  # non-NULL means this is a repost


async def handler(request: BookmarkListRequest, db: DBSession):
    """
    List a user's bookmarked posts, newest bookmark first.

    Logic:
    1. Query bookmarks for the user (optionally filtered by tags) with
       COUNT(*) OVER() window function to get total in one query
    2. Batch load posts, users, organizations, media, and likes
    3. Build and return paginated response
    """
    try:
        # Step 1: Fetch bookmarks + total count in one query
        bm_filters = [Bookmark.user_id == request.user_id]
        if request.tags:
            bm_filters.append(Bookmark.tags.overlap(request.tags))

        bm_query = (
            select(
                Bookmark,
                func.count().over().label('total_count')
            )
            .where(and_(*bm_filters))
            .order_by(desc(Bookmark.created_at))
            .offset(request.page * request.limit)
            .limit(request.limit)
        )
        bm_result = await db.execute(bm_query)
        bm_rows = bm_result.all()

        bookmarks = [row[0] for row in bm_rows]
        total_count = bm_rows[0][1] if bm_rows else 0

        if not bookmarks:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="No bookmarks found",
                data=[],
                pagination=get_pagination_dict(
                    total_count=0,
                    page=request.page,
                    limit=request.limit
                )
            )

        # Step 2: Batch load posts
        post_ids = [bm.post_id for bm in bookmarks]

        posts_query = select(Post).where(Post.id.in_(post_ids))
        posts_result = await db.execute(posts_query)
        posts_by_id = {post.id: post for post in posts_result.scalars().all()}

        # Step 3: Batch load users and organizations
        user_ids = {p.user_id for p in posts_by_id.values() if p.user_id}
        org_ids = {p.organization_id for p in posts_by_id.values() if p.organization_id}

        users_by_id = {}
        if user_ids:
            users_result = await db.execute(select(User).where(User.id.in_(user_ids)))
            users_by_id = {u.id: u for u in users_result.scalars().all()}

        orgs_by_id = {}
        if org_ids:
            orgs_result = await db.execute(select(Organization).where(Organization.id.in_(org_ids)))
            orgs_by_id = {o.id: o for o in orgs_result.scalars().all()}

        # Step 4: Batch load media
        media_by_post: dict = {}
        media_result = await db.execute(
            select(PostMedia)
            .where(PostMedia.post_id.in_(post_ids))
            .order_by(PostMedia.post_id, PostMedia.media_order.asc())
        )
        for media in media_result.scalars().all():
            media_by_post.setdefault(media.post_id, []).append(media)

        # Step 5: Batch load likes for the requesting user
        likes_result = await db.execute(
            select(Like.post_id).where(
                and_(
                    Like.user_id == request.user_id,
                    Like.post_id.in_(post_ids)
                )
            )
        )
        user_liked_post_ids = {row.post_id for row in likes_result}

        # Step 6: Build response
        output = []
        for bm in bookmarks:
            post = posts_by_id.get(bm.post_id)
            if not post or post.is_deleted:
                # Post was deleted after bookmarking – skip silently
                continue

            # Resolve author
            if post.organization_id and post.organization_id in orgs_by_id:
                org = orgs_by_id[post.organization_id]
                author = BookmarkAuthorInfo(
                    entity_type="ORG",
                    entity_id=org.id,
                    name=org.name,
                    username_or_slug=org.profile_id,
                    profile_photo_url=(
                        settings.s3_key_to_datastore_url(org.profile_photo_thumbnail_url)
                        if org.profile_photo_thumbnail_url else None
                    )
                )
            elif post.user_id and post.user_id in users_by_id:
                user_obj = users_by_id[post.user_id]
                author = BookmarkAuthorInfo(
                    entity_type="USER",
                    entity_id=user_obj.id,
                    name=user_obj.name or "Unknown User",
                    username_or_slug=user_obj.email,
                    profile_photo_url=(
                        settings.s3_key_to_datastore_url(user_obj.profile_photo_thumbnail_url)
                        if user_obj.profile_photo_thumbnail_url else None
                    )
                )
            else:
                logger.warning(f"[Bookmarks] Skipping post {post.id} – author not found")
                continue

            # Build media list
            media_list = [
                BookmarkMediaInfo(
                    media_id=m.id,
                    media_type=m.media_type,
                    filename=m.filename,
                    original_url=settings.s3_key_to_datastore_url(m.media_original_url),
                    thumbnail_url=settings.s3_key_to_datastore_url(m.media_thumbnail_url) if m.media_thumbnail_url else None,
                    medium_url=settings.s3_key_to_datastore_url(m.media_medium_url) if m.media_medium_url else None,
                    alt_text=m.alt_text,
                    media_order=m.media_order,
                    file_size=m.file_size,
                    mime_type=m.mime_type,
                    width=m.width,
                    height=m.height,
                    duration=m.duration
                )
                for m in media_by_post.get(post.id, [])
            ]

            output.append(BookmarkedPostResponse(
                bookmark_id=bm.id,
                bookmarked_at=bm.created_at.isoformat() if bm.created_at else None,
                post_uq_id=post.post_uq_id,
                post_id=post.id,
                author=author,
                content=post.content,
                post_type=post.post_type,
                visibility=post.visibility.value,
                tags=post.tags or [],
                like_count=post.like_count,
                comment_count=post.comment_count,
                repost_count=post.repost_count,
                view_count=post.view_count,
                is_edited=post.is_edited,
                edited_at=post.edited_at.isoformat() if post.edited_at else None,
                created_at=post.created_at.isoformat() if post.created_at else None,
                media_count=len(media_list),
                media=media_list,
                user_liked=(post.id in user_liked_post_ids),
                parent_post_id=post.parent_post_id
            ))

        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Bookmarks retrieved successfully",
            data=[item.model_dump() for item in output],
            pagination=get_pagination_dict(
                total_count=total_count,
                page=request.page,
                limit=request.limit
            )
        )

    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving bookmarks: {dbe}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving bookmarks"
        )
    except Exception as e:
        logger.error(f"Error retrieving bookmarks: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred retrieving bookmarks: {e}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler

    request = BookmarkListRequest(
        user_id=41,
        page=0,
        limit=20
    )

    result = test_handler(handler, request, stage='dev')
    print(result)
