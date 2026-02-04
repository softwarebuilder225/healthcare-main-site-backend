"""
Handler for editing existing posts with media management.
Allows updating content, tags, and managing media (add/delete).
"""
import logging
import json
from typing import Optional, List, Dict
from fastapi import HTTPException, status, UploadFile, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime
from better_profanity import profanity

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, PostMedia
from common.media.validators import validate_image_file, validate_video_file, validate_document_file
from common.media.storage import S3MediaStorage
from common.utils.util_user_permissions import check_org_admin_superadmin, check_kitsa_admin_superadmin
from social.posts.write.upload_media import upload_post_media, cleanup_uploaded_media
from social.posts.write.post_validation import validate_tags
from social.posts.write.handler_social_posts_write import MediaCreateRequest

logger = logging.getLogger(__name__)


class PostEditRequest(BaseModel):
    """Request model for editing a post"""
    post_uq_id: str = Field(..., description="Unique ID of the post to edit")
    content: Optional[str] = Field(None, description="Updated post content", min_length=1, max_length=10000)
    tags: Optional[List[str]] = Field(None, description="Updated list of tags (max 20, each max 50 chars)")
    add_media: Optional[List[MediaCreateRequest]] = Field(None, description="Metadata for media files to add (files uploaded separately)")
    delete_media_ids: Optional[List[int]] = Field(None, description="IDs of media to delete")
    
    # Server-side fields
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")
    organization_id: Optional[int] = Field(default=None, description="Organization ID (derived from user_context)")


class PostEditResponse(BaseModel):
    """Response model for post editing"""
    post_uq_id: str
    user_id: int
    organization_id: Optional[int]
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


async def parse_post_edit_request(request: Request) -> PostEditRequest:
    """
    Custom dependency to parse post edit request from multipart/form-data.
    Handles the nested structure: add_media[0][file], add_media[0][media_type], etc.
    Similar to parse_post_create_request pattern.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract required field
        post_uq_id = form_data.get("post_uq_id")
        if not post_uq_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="post_uq_id is required"
            )
        
        # Extract optional content
        content = form_data.get("content")
        
        # Parse tags (can be JSON string or comma-separated)
        tags = None
        tags_str = form_data.get("tags")
        if tags_str:
            try:
                # Try parsing as JSON first
                tags = json.loads(tags_str)
                if not isinstance(tags, list):
                    tags = None
            except (json.JSONDecodeError, TypeError):
                # If not JSON, try comma-separated
                if isinstance(tags_str, str):
                    tags = [tag.strip() for tag in tags_str.split(",") if tag.strip()]
        
        # Parse delete_media_ids (can be JSON string or comma-separated)
        delete_media_ids = None
        delete_media_ids_str = form_data.get("delete_media_ids")
        if delete_media_ids_str:
            try:
                # Try parsing as JSON first
                delete_media_ids = json.loads(delete_media_ids_str)
                if not isinstance(delete_media_ids, list):
                    delete_media_ids = None
                else:
                    # Convert to integers
                    delete_media_ids = [int(id) for id in delete_media_ids if str(id).isdigit()]
            except (json.JSONDecodeError, TypeError):
                # If not JSON, try comma-separated
                if isinstance(delete_media_ids_str, str):
                    delete_media_ids = []
                    for id_str in delete_media_ids_str.split(","):
                        try:
                            delete_media_ids.append(int(id_str.strip()))
                        except (ValueError, TypeError):
                            continue
        
        # Parse add_media from form data
        add_media_list = []
        
        # Find all media entries by looking for keys that start with "add_media["
        media_keys = [key for key in form_data.keys() if key.startswith("add_media[")]
        
        if media_keys:
            # Group by media index (extract number from add_media[N])
            media_indices = set()
            for key in media_keys:
                # Extract index from "add_media[N][field]"
                if "[" in key and "]" in key:
                    try:
                        index_str = key.split("[")[1].split("]")[0]
                        media_index = int(index_str)
                        media_indices.add(media_index)
                    except (ValueError, IndexError):
                        continue
            
            # Process each media index
            for media_index in sorted(media_indices):
                # Get file
                file_key = f"add_media[{media_index}][file]"
                file = form_data.get(file_key)
                
                # Get media_type (required)
                media_type_key = f"add_media[{media_index}][media_type]"
                media_type = form_data.get(media_type_key)
                
                if not media_type:
                    continue  # Skip if no media_type
                
                # Only include media items that have files
                if file and hasattr(file, 'filename'):
                    # Get optional fields
                    alt_text_key = f"add_media[{media_index}][alt_text]"
                    media_order_key = f"add_media[{media_index}][media_order]"
                    
                    alt_text = form_data.get(alt_text_key)
                    
                    # Parse media_order (default to 0)
                    media_order = 0
                    media_order_str = form_data.get(media_order_key)
                    if media_order_str:
                        try:
                            media_order = int(media_order_str)
                        except (ValueError, TypeError):
                            media_order = 0
                    
                    # Create MediaCreateRequest
                    media_item = MediaCreateRequest(
                        file=file,
                        media_type=media_type,
                        alt_text=alt_text,
                        media_order=media_order
                    )
                    add_media_list.append(media_item)
        
        # Create PostEditRequest
        return PostEditRequest(
            post_uq_id=post_uq_id,
            content=content,
            tags=tags,
            delete_media_ids=delete_media_ids if delete_media_ids else None,
            add_media=add_media_list if add_media_list else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing multipart form data: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid form data format: {str(e)}"
        )


async def handler(request: PostEditRequest, db: DBSession):
    """
    Edit an existing post with optional media management.
    
    Args:
        request: Post edit data with media (files embedded in add_media list)
        db: Database session
    
    Logic:
    - Load existing post by post_uq_id
    - Verify ownership (user_id matches or user is org admin)
    - Update content and/or tags if provided
    - Add new media files if provided (files in add_media objects)
    - Delete specified media files if provided
    - Set is_edited flag and edited_at timestamp
    - Return updated post details
    """
    uploaded_media_files = []
    deleted_media_s3_keys = []
    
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
        
        # Verify ownership
        is_owner = existing_post.user_id == request.user_id
        
        # Check if user is Kitsa admin (can edit any post)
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
                detail="You do not have permission to edit this post. Must be post creator, organization admin, or Kitsa admin."
            )
        
        # If org admin or kitsa admin is editing, update user_id to reflect the editor
        if (is_org_admin or is_kitsa_admin) and not is_owner:
            old_user_id = existing_post.user_id
            existing_post.user_id = request.user_id
            has_changes = True
            editor_type = "Kitsa admin" if is_kitsa_admin else "Org admin"
            logger.info(f"{editor_type} {request.user_id} editing post originally by {old_user_id}")
            
            # Clean up old user's media from S3 when user changes
            if existing_post.organization_id:
                old_media_prefix = f"public/social/posts/org/{existing_post.organization_id}/{existing_post.post_uq_id}/{old_user_id}/"
                try:
                    storage = S3MediaStorage()
                    old_media_objects = storage.list_objects(old_media_prefix)
                    if old_media_objects:
                        old_keys = [obj['Key'] for obj in old_media_objects]
                        logger.info(f"Cleaning up {len(old_keys)} old media objects from previous user {old_user_id}")
                        storage.delete_objects(old_keys)
                except Exception as e:
                    logger.warning(f"Failed to cleanup old user media: {str(e)}")
                    # Don't fail the edit if cleanup fails
        
        # Track if any changes were made
        has_changes = False
        
        # Update content if provided
        if request.content is not None:
            # Check for profanity in content
            if profanity.contains_profanity(request.content):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Post content contains inappropriate language. Please revise and try again."
                )
            
            existing_post.content = request.content
            has_changes = True
        
        # Update tags if provided
        if request.tags is not None:
            tags_list = validate_tags(request.tags)
            existing_post.tags = tags_list
            has_changes = True
        
        # Delete media if requested
        if request.delete_media_ids:
            for media_id in request.delete_media_ids:
                # Find the media record
                media_query = select(PostMedia).where(
                    and_(
                        PostMedia.id == media_id,
                        PostMedia.post_id == existing_post.id
                    )
                )
                media_result = await db.execute(media_query)
                media_to_delete = media_result.scalars().first()
                
                if media_to_delete:
                    # Store S3 info for cleanup
                    deleted_media_s3_keys.append({
                        "original_url": media_to_delete.media_original_url,
                        "thumbnail_url": media_to_delete.media_thumbnail_url,
                        "medium_url": media_to_delete.media_medium_url
                    })
                    
                    # Delete from database
                    await db.delete(media_to_delete)
                    has_changes = True
                    logger.info(f"Deleted media ID {media_id} from post {request.post_uq_id}")
        
        # Add new media if provided
        if request.add_media:
            # Filter to only media items that have files
            media_with_files = [m for m in request.add_media if m.file is not None]
            
            if media_with_files:
                logger.info(f"Adding {len(media_with_files)} new media files to post")
                
                # Validate total media count
                current_media_query = select(PostMedia).where(PostMedia.post_id == existing_post.id)
                current_media_result = await db.execute(current_media_query)
                current_media_count = len(current_media_result.scalars().all())
                
                if current_media_count + len(media_with_files) > 10:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Maximum 10 media files allowed per post. Current: {current_media_count}, trying to add: {len(media_with_files)}"
                    )
                
                for media_item in media_with_files:
                    # Validate file based on media type
                    if media_item.media_type == "image":
                        validate_image_file(media_item.file)
                    elif media_item.media_type == "video":
                        validate_video_file(media_item.file)
                    elif media_item.media_type in ["document", "pdf"]:
                        validate_document_file(media_item.file)
                    
                    # Read file data
                    file_data = await media_item.file.read()
                    
                    # Upload to S3
                    try:
                        upload_result = await upload_post_media(
                            file_data=file_data,
                            filename=media_item.file.filename,
                            media_type=media_item.media_type,
                            post_uq_id=existing_post.post_uq_id,
                            user_id=existing_post.user_id,
                            organization_id=existing_post.organization_id
                        )
                        
                        # Store upload info
                        uploaded_media_files.append({
                            "media_type": media_item.media_type,
                            "filename": media_item.file.filename,
                            "alt_text": media_item.alt_text,
                            "media_order": media_item.media_order,
                            **upload_result
                        })
                        
                    except Exception as e:
                        logger.error(f"Failed to upload media: {str(e)}")
                        # Clean up any previously uploaded files
                        cleanup_uploaded_media(uploaded_media_files)
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Failed to upload media file: {str(e)}"
                        )
            
            # Create media attachment records
            for media_item in uploaded_media_files:
                post_media = PostMedia(
                    post_id=existing_post.id,
                    media_type=media_item["media_type"],
                    filename=media_item["filename"],
                    media_original_url=media_item["media_original_url"],
                    media_thumbnail_url=media_item.get("media_thumbnail_url"),
                    media_medium_url=media_item.get("media_medium_url"),
                    alt_text=media_item.get("alt_text"),
                    media_order=media_item.get("media_order", 0),
                    file_size=media_item.get("file_size"),
                    mime_type=media_item.get("mime_type"),
                    width=media_item.get("width"),
                    height=media_item.get("height")
                )
                db.add(post_media)
            
            has_changes = True
        
        # Set edited flag if any changes were made
        if has_changes:
            existing_post.is_edited = True
            existing_post.edited_at = datetime.utcnow()
        
        # Commit changes
        await db.commit()
        
        # Clean up deleted media from S3 after successful commit
        if deleted_media_s3_keys:
            storage = S3MediaStorage()
            for media_info in deleted_media_s3_keys:
                # Delete the S3 objects directly (they're already in S3 key format)
                try:
                    keys_to_delete = [
                        media_info["original_url"],
                        media_info["thumbnail_url"],
                        media_info["medium_url"]
                    ]
                    keys_to_delete = [k for k in keys_to_delete if k]  # Filter out None values
                    
                    if keys_to_delete:
                        logger.info(f"Deleting {len(keys_to_delete)} S3 objects for deleted media")
                        storage.delete_objects(keys_to_delete)
                except Exception as e:
                    logger.error(f"Failed to delete S3 objects: {str(e)}")
                    # Don't fail the whole operation if S3 cleanup fails
        
        # Get updated media count
        final_media_query = select(PostMedia).where(PostMedia.post_id == existing_post.id)
        final_media_result = await db.execute(final_media_query)
        final_media_count = len(final_media_result.scalars().all())
        
        # Prepare response
        response = PostEditResponse(
            post_uq_id=existing_post.post_uq_id,
            user_id=existing_post.user_id,
            organization_id=existing_post.organization_id,
            content=existing_post.content,
            post_type=existing_post.post_type.value,
            visibility=existing_post.visibility.value,
            tags=existing_post.tags,
            like_count=existing_post.like_count,
            comment_count=existing_post.comment_count,
            repost_count=existing_post.repost_count,
            view_count=existing_post.view_count,
            is_edited=existing_post.is_edited,
            edited_at=existing_post.edited_at.isoformat() if existing_post.edited_at else None,
            created_at=existing_post.created_at.isoformat() if existing_post.created_at else None,
            media_count=final_media_count
        )
        
        logger.info(f"Post edited: ID={existing_post.id}, changes={has_changes}, media_added={len(uploaded_media_files)}, media_deleted={len(request.delete_media_ids or [])}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post updated successfully",
            data=response.model_dump()
        )
        
    except HTTPException:
        # Clean up uploaded media on HTTP errors
        if uploaded_media_files:
            cleanup_uploaded_media(uploaded_media_files)
        raise
        
    except SQLAlchemyError as dbe:
        await db.rollback()
        # Clean up uploaded media on DB errors
        if uploaded_media_files:
            cleanup_uploaded_media(uploaded_media_files)
        logger.error(f"Database error editing post: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while editing post"
        )
        
    except Exception as e:
        await db.rollback()
        # Clean up uploaded media on any error
        if uploaded_media_files:
            cleanup_uploaded_media(uploaded_media_files)
        logger.error(f"Error editing post: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred editing the post: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler, MockUploadFile
    from social.posts.write.handler_social_posts_write import MediaCreateRequest
    
    # Test case: User editing post content and adding media
    # Note: Use an actual post_uq_id from a post you created
    request = PostEditRequest(
        post_uq_id="1769131691721078169",  # Use the post created in write handler test
        user_id=1,
        organization_id=None,
        content="Updated content for my post!",
        tags=["updated", "edited", "research"],
        add_media=[
            MediaCreateRequest(
                file=MockUploadFile("updated_facility.jpg", size=(800, 600), color='purple'),
                media_type="image",
                alt_text="Clinical trial facility",
                media_order=0
            )
        ]
    )
    
    print("🧪 Testing Post Edit Handler")
    print("=" * 50)
    result = test_handler(handler, request, stage='dev')
    print(result)
