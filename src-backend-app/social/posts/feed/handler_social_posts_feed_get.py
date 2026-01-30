"""
Handler for retrieving a user's personalized feed.
Returns posts from followed users/organizations plus the user's own posts.
"""
import logging
from typing import Optional, List, Dict, Any
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import SQLAlchemyError

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, PostMedia, Follow, Like
from common.sqlalchemy_models.user.user import User
from common.sqlalchemy_models.user.org import Organization
from common.utils.pagination import get_pagination_dict
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class FeedRequest(BaseModel):
    """Request model for getting user feed"""
    user_id: int = Field(..., description="User ID requesting the feed (from user_context)")
    page: int = Field(0, ge=0, description="Page number (0-based)")
    limit: int = Field(20, ge=1, le=100, description="Number of posts per page")


class PostAuthorInfo(BaseModel):
    """Information about the post author"""
    entity_type: str  # "USER" or "ORG"
    entity_id: int
    name: str
    username_or_slug: str
    profile_photo_url: Optional[str]


class PostMediaInfo(BaseModel):
    """Media information for a post"""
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
    duration: Optional[int]  # For videos


class FeedPostResponse(BaseModel):
    """Individual post in the feed"""
    post_uq_id: str
    post_id: int
    author: PostAuthorInfo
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
    media: List[PostMediaInfo]  # List of media attachments
    user_liked: bool  # Has the requesting user liked this post?
    is_following_author: bool  # Is the requesting user following the author?


async def handler(request: FeedRequest, db: DBSession):
    """
    Get personalized feed for a user.
    
    Logic:
    1. Get list of followed users/orgs from social.follows
    2. Query posts WHERE:
       - Author is a followed user (organization_id IS NULL AND user_id IN followed_users)
       - Author is a followed org (organization_id IN followed_orgs)
       - Author is the requesting user themselves
    3. Filter is_deleted = false, apply visibility rules
    4. JOIN with User/Organization for author details
    5. Add engagement flags (user_liked, is_following_author)
    6. Order by created_at DESC
    7. Apply pagination
    8. Return with PaginationMeta
    """
    try:
        user_id = request.user_id
        
        # Step 1: Get followed users and organizations
        followed_users = []
        followed_orgs = []
        
        # Query follows where this user is the follower
        follows_query = select(Follow).where(
            or_(
                Follow.follower_user_id == user_id,
                # Could also include follows by user's active org if needed
            )
        )
        follows_result = await db.execute(follows_query)
        follows = follows_result.scalars().all()
        
        for follow in follows:
            if follow.following_user_id:
                followed_users.append(follow.following_user_id)
            if follow.following_org_id:
                followed_orgs.append(follow.following_org_id)
        
        logger.info(f"User {user_id} follows {len(followed_users)} users and {len(followed_orgs)} orgs")
        
        # Step 2: Build query for feed posts
        # Posts are from:
        # 1. Followed users (personal posts: organization_id IS NULL)
        # 2. Followed organizations
        # 3. User's own posts
        
        conditions = []
        
        # User's own posts
        conditions.append(Post.user_id == user_id)
        
        # Posts from followed users (personal posts only)
        if followed_users:
            conditions.append(
                and_(
                    Post.user_id.in_(followed_users),
                    Post.organization_id.is_(None)
                )
            )
        
        # Posts from followed organizations
        if followed_orgs:
            conditions.append(Post.organization_id.in_(followed_orgs))
        
        # If user doesn't follow anyone and has no posts, return empty feed
        if not conditions:
            return StandardResponse(
                status=ResponseStatus.SUCCESS,
                message="Feed retrieved successfully",
                data=[],
                pagination=get_pagination_dict(
                    total_count=0,
                    page=request.page,
                    limit=request.limit
                )
            )
        
        # Build main query
        feed_query = select(Post).where(
            and_(
                or_(*conditions),
                Post.is_deleted == False,
                # Only show public posts in feed (can be extended for network/followers_only)
                Post.visibility == 'public'
            )
        ).order_by(desc(Post.created_at))
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(Post).where(
            and_(
                or_(*conditions),
                Post.is_deleted == False,
                Post.visibility == 'public'
            )
        )
        count_result = await db.execute(count_query)
        total_posts = count_result.scalar() or 0
        
        # Apply pagination
        feed_query = feed_query.offset(request.page * request.limit).limit(request.limit)
        
        # Execute query
        result = await db.execute(feed_query)
        posts = result.scalars().all()
        
        # Step 3: Get media for each post
        post_ids = [post.id for post in posts]
        media_counts = {}
        media_by_post = {}
        
        if post_ids:
            # Get media count
            media_count_query = select(
                PostMedia.post_id,
                func.count(PostMedia.id).label('count')
            ).where(
                PostMedia.post_id.in_(post_ids)
            ).group_by(PostMedia.post_id)
            
            media_result = await db.execute(media_count_query)
            media_counts = {row.post_id: row.count for row in media_result}
            
            # Get all media records for these posts
            media_query = select(PostMedia).where(
                PostMedia.post_id.in_(post_ids)
            ).order_by(PostMedia.media_order.asc())
            
            media_records_result = await db.execute(media_query)
            media_records = media_records_result.scalars().all()
            
            # Group media by post_id
            for media in media_records:
                if media.post_id not in media_by_post:
                    media_by_post[media.post_id] = []
                media_by_post[media.post_id].append(media)
        
        # Step 4: Get user's likes for these posts
        user_liked_post_ids = set()
        
        if post_ids:
            likes_query = select(Like.post_id).where(
                and_(
                    Like.user_id == user_id,
                    Like.post_id.in_(post_ids)
                )
            )
            likes_result = await db.execute(likes_query)
            user_liked_post_ids = {row.post_id for row in likes_result}
        
        # Step 5: Build response with author details
        feed_posts = []
        
        for post in posts:
            # Determine author info
            if post.organization_id:
                # Post by organization - fetch org details
                org_query = select(Organization).where(Organization.id == post.organization_id)
                org_result = await db.execute(org_query)
                org = org_result.scalars().first()
                
                if org:
                    author = PostAuthorInfo(
                        entity_type="ORG",
                        entity_id=org.id,
                        name=org.name,
                        username_or_slug=org.profile_id,
                        profile_photo_url=org.logo_url
                    )
                else:
                    # Org deleted, skip post
                    continue
            else:
                # Personal post by user - fetch user details
                user_query = select(User).where(User.id == post.user_id)
                user_result = await db.execute(user_query)
                user = user_result.scalars().first()
                
                if user:
                    author = PostAuthorInfo(
                        entity_type="USER",
                        entity_id=user.id,
                        name=user.name or "Unknown User",
                        username_or_slug=user.email,  # Use email as identifier since no username field
                        profile_photo_url=user.profile_photo_original_url
                    )
                else:
                    # User deleted, skip post
                    continue
            
            # Check if user is following the author
            is_following = False
            if author.entity_type == "USER" and author.entity_id in followed_users:
                is_following = True
            elif author.entity_type == "ORG" and author.entity_id in followed_orgs:
                is_following = True
            elif author.entity_id == user_id:  # User's own post
                is_following = False  # Don't show "following" for own posts
            
            # Build media info list for this post
            media_list = []
            post_media_records = media_by_post.get(post.id, [])
            
            for media in post_media_records:
                media_info = PostMediaInfo(
                    media_id=media.id,
                    media_type=media.media_type,
                    filename=media.filename,
                    original_url=settings.s3_key_to_datastore_url(media.media_original_url),
                    thumbnail_url=settings.s3_key_to_datastore_url(media.media_thumbnail_url) if media.media_thumbnail_url else None,
                    medium_url=settings.s3_key_to_datastore_url(media.media_medium_url) if media.media_medium_url else None,
                    alt_text=media.alt_text,
                    media_order=media.media_order,
                    file_size=media.file_size,
                    mime_type=media.mime_type,
                    width=media.width,
                    height=media.height,
                    duration=media.duration
                )
                media_list.append(media_info)
            
            # Build post response
            feed_post = FeedPostResponse(
                post_uq_id=post.post_uq_id,
                post_id=post.id,
                author=author,
                content=post.content,
                post_type=post.post_type.value,
                visibility=post.visibility.value,
                tags=post.tags or [],
                like_count=post.like_count,
                comment_count=post.comment_count,
                repost_count=post.repost_count,
                view_count=post.view_count,
                is_edited=post.is_edited,
                edited_at=post.edited_at.isoformat() if post.edited_at else None,
                created_at=post.created_at.isoformat() if post.created_at else None,
                media_count=media_counts.get(post.id, 0),
                media=media_list,
                user_liked=(post.id in user_liked_post_ids),
                is_following_author=is_following
            )
            
            feed_posts.append(feed_post)
        
        # Calculate pagination
        total_pages = (total_posts + request.limit - 1) // request.limit if total_posts > 0 else 0
        
        logger.info(f"Retrieved {len(feed_posts)} posts for user {user_id} (page {request.page})")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Feed retrieved successfully",
            data=[post.model_dump() for post in feed_posts],
            pagination=get_pagination_dict(
                total_count=total_posts,
                page=request.page,
                limit=request.limit
            )
        )
        
    except SQLAlchemyError as dbe:
        logger.error(f"Database error retrieving feed: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving feed"
        )
        
    except Exception as e:
        logger.error(f"Error retrieving feed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred retrieving the feed: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test case: Get feed for user
    request = FeedRequest(
        user_id=1,
        page=0,
        limit=20
    )
    
    result = test_handler(handler, request, stage='dev')
    print(result)
