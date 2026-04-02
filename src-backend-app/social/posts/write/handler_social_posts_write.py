import logging
import time
import random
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
from common.media.parsers import parse_tags_from_form, parse_int_from_form, parse_enum_from_form, parse_media_array_from_form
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
    post_metadata: Optional[Dict] = Field(default={}, description="Additional metadata for the post (optional free-form JSON)")
    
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
    post_metadata: dict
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
    Parse post creation request from multipart/form-data.
    Uses common parsing utilities for consistency.
    """
    try:
        # Parse multipart form data
        form_data = await request.form()
        
        # Extract required field
        content = form_data.get("content")
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="content is required"
            )
        
        # Parse enum fields with defaults
        post_type = parse_enum_from_form(
            form_data.get("post_type", "general"),
            PostType,
            PostType.GENERAL
        )
        
        visibility = parse_enum_from_form(
            form_data.get("visibility", "public"),
            VisibilityType,
            VisibilityType.PUBLIC
        )
        
        # Parse tags using common utility
        tags = parse_tags_from_form(form_data.get("tags"))
        
        # Parse parent_post_id using common utility
        parent_post_id = parse_int_from_form(form_data.get("parent_post_id"))
        
        # Parse media array using common utility
        media_list = parse_media_array_from_form(form_data, "media", MediaCreateRequest)
        
        # Create PostCreateRequest
        return PostCreateRequest(
            content=content,
            post_type=post_type,
            visibility=visibility,
            tags=tags,
            parent_post_id=parent_post_id,
            media=media_list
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
            post_metadata=request.post_metadata,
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
            post_metadata=new_post.post_metadata,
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
        user_id=69,
        organization_id=1,
        content="Excited to announce our new Phase III clinical trial for cancer treatment!",
        post_metadata={"trial_id": "CT-12345", "disease_area": "oncology", "phase": "III"},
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
    result = test_handler(handler, request, stage='dev', db='m')
    print(result)
