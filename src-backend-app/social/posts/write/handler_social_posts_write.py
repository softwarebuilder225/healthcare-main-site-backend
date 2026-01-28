import logging
import time
import random
import json
from typing import Optional, List, Dict
from fastapi import HTTPException, status, UploadFile, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from better_profanity import profanity

from common.db.dependencies import DBSession
from common.models.api_models import StandardResponse, ResponseStatus
from common.sqlalchemy_models.social.social_media import Post, PostMedia
from common.sqlalchemy_models.social.enums import PostType, VisibilityType
from common.media.validators import validate_image_file, validate_video_file, validate_document_file
from social.posts.write.upload_media import upload_post_media, cleanup_uploaded_media
from social.posts.write.post_validation import validate_tags

logger = logging.getLogger(__name__)


def generate_post_id() -> str:
    """Generate a Twitter-style numeric ID string (e.g., 2014309371048792339)"""
    timestamp_ms = int(time.time() * 1000)
    random_suffix = random.randint(0, 999999)
    return f"{timestamp_ms}{random_suffix:06d}"


class MediaCreateRequest(BaseModel):
    """Metadata for a media file (file uploaded separately)"""
    file: Optional[UploadFile] = Field(None, description="The actual file to upload")
    media_type: str = Field(..., description="Type of media: image, video, pdf, document")
    title: Optional[str] = Field(None, description="Media title")
    description: Optional[str] = Field(None, description="Media description")
    alt_text: Optional[str] = Field(None, description="Alt text for accessibility")
    media_order: int = Field(0, description="Display order")
    
    @field_validator('media_type')
    @classmethod
    def validate_media_type(cls, v):
        valid_types = ['image', 'video', 'pdf', 'document']
        if v not in valid_types:
            raise ValueError(f"media_type must be one of: {', '.join(valid_types)}")
        return v


class PostCreateRequest(BaseModel):
    """Request model for creating a post"""
    content: str = Field(..., description="Post content/text", min_length=1, max_length=10000)
    post_type: PostType = Field(PostType.GENERAL, description="Type of post")
    visibility: VisibilityType = Field(VisibilityType.PUBLIC, description="Visibility level")
    tags: Optional[List[str]] = Field(default=None, description="List of tags (max 20, each max 50 chars)")
    parent_post_id: Optional[int] = Field(None, description="ID of parent post (for reposts)")
    media: Optional[List[MediaCreateRequest]] = Field(default=None, description="List of media metadata (files uploaded separately)")
    
    # Server-side fields (populated from user_context, not from request body)
    user_id: Optional[int] = Field(default=None, description="User ID (derived from user_context)")
    organization_id: Optional[int] = Field(default=None, description="Organization ID if posting as org (derived from user_context)")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "content": "Excited to announce our new Phase III clinical trial for cancer treatment!",
                "post_type": "trial_announcement",
                "visibility": "public",
                "tags": ["oncology", "phase3", "clinical-trial"]
            }
        }
    }


class PostResponse(BaseModel):
    """Response model for post creation"""
    post_uq_id: str
    user_id: int
    organization_id: Optional[int]
    content: str
    post_type: str
    visibility: str
    tags: List[str]
    parent_post_id: Optional[int]
    like_count: int
    comment_count: int
    repost_count: int
    view_count: int
    is_edited: bool
    created_at: str
    media_count: int


async def parse_post_create_request(request: Request) -> PostCreateRequest:
    """
    Custom dependency to parse post creation request from multipart/form-data.
    Handles the nested structure: media[0][file], media[0][media_type], etc.
    Similar to parse_org_photo_upload_form pattern.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract basic fields
        content = form_data.get("content")
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="content is required"
            )
        
        # Parse optional fields
        post_type_str = form_data.get("post_type", "general")
        try:
            post_type = PostType(post_type_str)
        except ValueError:
            post_type = PostType.GENERAL
        
        visibility_str = form_data.get("visibility", "public")
        try:
            visibility = VisibilityType(visibility_str)
        except ValueError:
            visibility = VisibilityType.PUBLIC
        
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
        
        # Parse parent_post_id
        parent_post_id = None
        parent_post_id_str = form_data.get("parent_post_id")
        if parent_post_id_str:
            try:
                parent_post_id = int(parent_post_id_str)
            except (ValueError, TypeError):
                parent_post_id = None
        
        # Parse media from form data
        media_list = []
        
        # Find all media entries by looking for keys that start with "media["
        media_keys = [key for key in form_data.keys() if key.startswith("media[")]
        
        if media_keys:
            # Group by media index (extract number from media[N])
            media_indices = set()
            for key in media_keys:
                # Extract index from "media[N][field]"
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
                file_key = f"media[{media_index}][file]"
                file = form_data.get(file_key)
                
                # Get media_type (required)
                media_type_key = f"media[{media_index}][media_type]"
                media_type = form_data.get(media_type_key)
                
                if not media_type:
                    continue  # Skip if no media_type
                
                # Only include media items that have files
                if file and hasattr(file, 'filename'):
                    # Get optional fields
                    title_key = f"media[{media_index}][title]"
                    description_key = f"media[{media_index}][description]"
                    alt_text_key = f"media[{media_index}][alt_text]"
                    media_order_key = f"media[{media_index}][media_order]"
                    
                    title = form_data.get(title_key)
                    description = form_data.get(description_key)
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
                        title=title,
                        description=description,
                        alt_text=alt_text,
                        media_order=media_order
                    )
                    media_list.append(media_item)
        
        # Create PostCreateRequest
        return PostCreateRequest(
            content=content,
            post_type=post_type,
            visibility=visibility,
            tags=tags,
            parent_post_id=parent_post_id,
            media=media_list if media_list else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error parsing multipart form data: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid form data format: {str(e)}"
        )


async def handler(request: PostCreateRequest, db: DBSession):
    """
    Create a new post with optional media attachments.
    
    Args:
        request: Post data with media (files embedded in media list)
        db: Database session
    
    Logic:
    - User/org existence already validated by user_context authentication
    - If parent_post_id provided (repost), validate parent post exists
    - Upload media files to S3 if provided
    - Create post record
    - Create media attachment records
    - Return created post details
    """
    uploaded_media_files = []
    
    try:
        # Validate tags list
        tags_list = validate_tags(request.tags or [])
        
        # Check for profanity in content
        if profanity.contains_profanity(request.content):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Post content contains inappropriate language. Please revise and try again."
            )
        
        # Generate unique post ID early (needed for media upload paths)
        post_uq_id = generate_post_id()
        
        # Validate parent post if this is a repost
        if request.parent_post_id:
            parent_query = select(Post).where(
                Post.id == request.parent_post_id,
                Post.is_deleted == False
            )
            result = await db.execute(parent_query)
            parent_post = result.scalars().first()
            
            if not parent_post:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Parent post with ID {request.parent_post_id} not found or has been deleted"
                )
        
        # Upload media files if provided
        if request.media:
            # Filter to only media items that have files
            media_with_files = [m for m in request.media if m.file is not None]
            
            if media_with_files:
                logger.info(f"Uploading {len(media_with_files)} media files")
                
                # Validate max 10 media files
                if len(media_with_files) > 10:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Maximum 10 media files allowed per post"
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
                            post_uq_id=post_uq_id,
                            user_id=request.user_id,
                            organization_id=request.organization_id
                        )
                        
                        # Store upload info
                        uploaded_media_files.append({
                            "media_type": media_item.media_type,
                            "filename": media_item.file.filename,
                            "title": media_item.title or media_item.file.filename,
                            "description": media_item.description,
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
        
        # Create post record
        new_post = Post(
            post_uq_id=post_uq_id,
            user_id=request.user_id,
            organization_id=request.organization_id,
            content=request.content,
            post_type=request.post_type,
            visibility=request.visibility,
            tags=tags_list,
            parent_post_id=request.parent_post_id,
            like_count=0,
            comment_count=0,
            repost_count=0,
            view_count=0,
            is_edited=False,
            is_deleted=False
        )
        
        db.add(new_post)
        await db.flush()  # Get the post ID without committing
        
        # Create media attachments if uploaded
        media_count = 0
        if uploaded_media_files:
            for media_item in uploaded_media_files:
                post_media = PostMedia(
                    post_id=new_post.id,
                    media_type=media_item["media_type"],
                    filename=media_item["filename"],
                    media_original_url=media_item["media_original_url"],
                    media_thumbnail_url=media_item.get("media_thumbnail_url"),
                    media_medium_url=media_item.get("media_medium_url"),
                    title=media_item.get("title"),
                    description=media_item.get("description"),
                    alt_text=media_item.get("alt_text"),
                    media_order=media_item.get("media_order", 0),
                    file_size=media_item.get("file_size"),
                    mime_type=media_item.get("mime_type"),
                    width=media_item.get("width"),
                    height=media_item.get("height")
                )
                db.add(post_media)
                media_count += 1
        
        await db.commit()
        
        # Prepare response
        response = PostResponse(
            post_uq_id=new_post.post_uq_id,
            user_id=new_post.user_id,
            organization_id=new_post.organization_id,
            content=new_post.content,
            post_type=new_post.post_type.value,
            visibility=new_post.visibility.value,
            tags=new_post.tags,
            parent_post_id=new_post.parent_post_id,
            like_count=new_post.like_count,
            comment_count=new_post.comment_count,
            repost_count=new_post.repost_count,
            view_count=new_post.view_count,
            is_edited=new_post.is_edited,
            created_at=new_post.created_at.isoformat() if new_post.created_at else None,
            media_count=media_count
        )
        
        logger.info(f"Post created: ID={new_post.id}, user_id={new_post.user_id}, org_id={new_post.organization_id}, type={new_post.post_type.value}")
        
        return StandardResponse(
            status=ResponseStatus.SUCCESS,
            message="Post created successfully",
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
        logger.error(f"Database error creating post: {str(dbe)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while creating post"
        )
        
    except Exception as e:
        await db.rollback()
        # Clean up uploaded media on any error
        if uploaded_media_files:
            cleanup_uploaded_media(uploaded_media_files)
        logger.error(f"Error creating post: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred creating the post: {str(e)}"
        )


if __name__ == "__main__":
    from common.utils.utils_test import test_handler, MockUploadFile
    
    # Test case: User creating a post with media
    request = PostCreateRequest(
        user_id=1,
        organization_id=1,
        content="Excited to announce our new Phase III clinical trial for cancer treatment!",
        post_type=PostType.TRIAL_ANNOUNCEMENT,
        visibility=VisibilityType.PUBLIC,
        tags=["oncology", "phase3", "clinical-trial"],
        media=[
            MediaCreateRequest(
                file=MockUploadFile("trial_facility.jpg", size=(800, 600), color='blue'),
                media_type="image",
                title="Clinical Trial Facility",
                description="Our state-of-the-art research facility",
                alt_text="Modern medical research building",
                media_order=0
            ),
            MediaCreateRequest(
                file=MockUploadFile("research_team.jpg", size=(800, 600), color='green'),
                media_type="image",
                title="Research Team",
                description="Our dedicated research team",
                alt_text="Group photo of medical researchers",
                media_order=1
            )
        ]
    )
    
    print("🧪 Testing Post Creation Handler")
    print("=" * 50)
    result = test_handler(handler, request, stage='dev')
    print(result)
