"""
Handler for deleting posts.
Allows post owner, org admins, and Kitsa admins to delete posts.
"""
import logging
from typing import Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, PostMedia
from common.media.storage import DataStoreBucketStorage
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin

logger = logging.getLogger(__name__)


class PostDeleteRequest(BaseModel):
    """Request model for deleting a post or post media"""
    post_uq_id: str = Field(..., description="Unique ID of the post to delete")
    media_ids: Optional[list[int]] = Field(default=None, description="Optional: List of specific media IDs to delete. If provided, only media is deleted, not the post.")
    
    # Server-side fields
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")
    organization_id: Optional[int] = Field(default=None, description="Organization ID (derived from user_context)")


class PostDeleteResponse(BaseModel):
    """Response model for post/media deletion"""
    post_uq_id: str
    deleted_at: Optional[str] = None
    media_deleted: int
    post_deleted: bool = Field(default=False, description="True if entire post was deleted, False if only media was deleted")


async def handler(request: PostDeleteRequest, db: DBSession):
    """
    Delete a post or specific media from a post.
    
    Args:
        request: Post delete request with post_uq_id and optional media_ids
        db: Database session
    
    Permissions:
    - Post owner can delete their own post/media
    - Organization admin/superadmin can delete posts/media from their organization
    - Kitsa admin/superadmin can delete any post/media
    
    Logic:
    - If media_ids provided: Delete only those specific media files (keep post)
    - If media_ids not provided: Delete entire post (soft delete) + cleanup all media
    - Verify permissions (owner, org admin, or Kitsa admin)
    - Clean up S3 media
    - Return deletion confirmation
    """
    try:
        # Load existing post
        post_query = select(Post).where(
            Post.post_uq_id == request.post_uq_id,
            Post.is_deleted == False
        )
        result = await db.execute(post_query)
        existing_post = result.scalars().first()
        
        if not existing_post:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Post with ID {request.post_uq_id} not found or has been deleted"
            )
        
        # Check permissions
        is_owner = existing_post.user_id == request.user_id
        
        # Check if user is Kitsa admin (can delete any post)
        is_kitsa_admin = await check_kitsa_admin_superadmin(request.user_id, db)
        
        # Check if user is org admin for organization posts
        is_org_admin = False
        if existing_post.organization_id:
            is_org_admin = await check_org_admin_superadmin(
                request.user_id, 
                existing_post.organization_id, 
                db
            )
        
        if not (is_owner or is_org_admin or is_kitsa_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to delete this post. Must be post creator, organization admin, or Kitsa admin."
            )
        
        # Determine operation: delete media only or delete entire post
        if request.media_ids:
            # Delete only specific media (keep post)
            return await delete_media_only(
                db=db,
                existing_post=existing_post,
                media_ids=request.media_ids,
                request_user_id=request.user_id,
                is_owner=is_owner,
                is_org_admin=is_org_admin,
                is_kitsa_admin=is_kitsa_admin
            )
        else:
            # Delete entire post
            return await delete_entire_post(
                db=db,
                existing_post=existing_post,
                request_user_id=request.user_id,
                is_owner=is_owner,
                is_org_admin=is_org_admin,
                is_kitsa_admin=is_kitsa_admin
            )
        
    except HTTPException:
        raise
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        logger.error(f"Database error deleting post: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting post"
        )
        
    except Exception as e:
        await db.rollback()
        logger.error(f"Error deleting post: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred deleting the post: {str(e)}"
        )


async def delete_media_only(
    db: DBSession,
    existing_post: Post,
    media_ids: list[int],
    request_user_id: int,
    is_owner: bool,
    is_org_admin: bool,
    is_kitsa_admin: bool
):
    """
    Delete only specific media from a post (keep the post).
    
    Args:
        db: Database session
        existing_post: The post object
        media_ids: List of media IDs to delete
        request_user_id: User making the request
        is_owner: Whether user owns the post
        is_org_admin: Whether user is org admin
        is_kitsa_admin: Whether user is Kitsa admin
    
    Returns:
        StandardResponse with deletion details
    """
    try:
        # Get media items to delete
        media_query = select(PostMedia).where(
            and_(
                PostMedia.post_id == existing_post.id,
                PostMedia.id.in_(media_ids)
            )
        )
        media_result = await db.execute(media_query)
        media_items_to_delete = media_result.scalars().all()
        
        if not media_items_to_delete:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No media found with provided IDs for post {existing_post.post_uq_id}"
            )
        
        # Collect S3 keys before deleting from DB
        keys_to_delete = []
        for media_item in media_items_to_delete:
            urls = [
                media_item.media_original_url,
                media_item.media_thumbnail_url,
                media_item.media_medium_url
            ]
            keys_to_delete.extend(url for url in urls if url)
        
        # Delete media from database
        for media_item in media_items_to_delete:
            await db.delete(media_item)
        
        await db.commit()
        
        # Clean up S3 after successful commit
        if keys_to_delete:
            try:
                storage = DataStoreBucketStorage()
                logger.info(f"Deleting {len(keys_to_delete)} S3 objects for media removal from post {existing_post.post_uq_id}")
                storage.delete_objects(keys_to_delete)
            except Exception as e:
                logger.error(f"Failed to delete S3 objects: {str(e)}")
                # Don't fail the operation if S3 cleanup fails
        
        # Prepare response
        response = PostDeleteResponse(
            post_uq_id=existing_post.post_uq_id,
            deleted_at=None,
            media_deleted=len(media_items_to_delete),
            post_deleted=False
        )
        
        logger.info(f"Media deleted from post: post_uq_id={existing_post.post_uq_id}, media_count={len(media_items_to_delete)}, by_user={request_user_id}, is_owner={is_owner}, is_org_admin={is_org_admin}, is_kitsa_admin={is_kitsa_admin}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message=f"Successfully deleted {len(media_items_to_delete)} media item(s) from post",
            data=response.model_dump()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Error deleting media: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred deleting media: {str(e)}"
        )


async def delete_entire_post(
    db: DBSession,
    existing_post: Post,
    request_user_id: int,
    is_owner: bool,
    is_org_admin: bool,
    is_kitsa_admin: bool
):
    """
    Delete entire post (soft delete) and cleanup all media.
    
    Args:
        db: Database session
        existing_post: The post object
        request_user_id: User making the request
        is_owner: Whether user owns the post
        is_org_admin: Whether user is org admin
        is_kitsa_admin: Whether user is Kitsa admin
    
    Returns:
        StandardResponse with deletion details
    """
    try:
        # Soft delete the post
        existing_post.is_deleted = True
        existing_post.deleted_at = datetime.now(timezone.utc)
        
        # Get all media for cleanup
        media_query = select(PostMedia).where(PostMedia.post_id == existing_post.id)
        media_result = await db.execute(media_query)
        post_media_items = media_result.scalars().all()
        
        # Commit the soft delete
        await db.commit()
        
        # Clean up S3 media after successful commit
        media_deleted_count = 0
        if post_media_items:
            storage = DataStoreBucketStorage()
            keys_to_delete = []
            
            for media_item in post_media_items:
                urls = [
                    media_item.media_original_url,
                    media_item.media_thumbnail_url,
                    media_item.media_medium_url
                ]
                keys_to_delete.extend(url for url in urls if url)
            
            if keys_to_delete:
                try:
                    logger.info(f"Deleting {len(keys_to_delete)} S3 objects for deleted post {existing_post.post_uq_id}")
                    storage.delete_objects(keys_to_delete)
                    media_deleted_count = len(post_media_items)
                except Exception as e:
                    logger.error(f"Failed to delete S3 objects: {str(e)}")
                    # Don't fail the delete if S3 cleanup fails
        
        # Prepare response
        response = PostDeleteResponse(
            post_uq_id=existing_post.post_uq_id,
            deleted_at=existing_post.deleted_at.isoformat() if existing_post.deleted_at else None,
            media_deleted=media_deleted_count,
            post_deleted=True
        )
        
        logger.info(f"Post deleted: post_uq_id={existing_post.post_uq_id}, by_user={request_user_id}, is_owner={is_owner}, is_org_admin={is_org_admin}, is_kitsa_admin={is_kitsa_admin}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post deleted successfully",
            data=response.model_dump()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Error deleting post: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred deleting the post: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler
    
    # Test case 1: Delete entire post
    print("🧪 Test 1: Delete Entire Post")
    print("=" * 50)
    request_full = PostDeleteRequest(
        post_uq_id="1769131691721078169",
        user_id=1,
        organization_id=None,
        media_ids=[9,10]
    )
    result = test_handler(handler, request_full, stage='dev')
    print(result)
    print()
    
    # Test case 2: Delete only specific media (uncomment to test)
    # print("🧪 Test 2: Delete Only Media")
    # print("=" * 50)
    # request_media = PostDeleteRequest(
    #     post_uq_id="1769130966183607601",
    #     media_ids=[1, 2],  # Specify media IDs to delete
    #     user_id=1,
    #     organization_id=None
    # )
    # result = test_handler(handler, request_media, stage='dev')
    # print(result)
