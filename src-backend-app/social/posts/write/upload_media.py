"""
Utility functions for uploading social post media to S3.
Handles image processing and upload for post attachments.
"""
import logging
from typing import Optional, Dict, List
from io import BytesIO
from PIL import Image

from common.utils.config_settings import get_settings
from common.media.uploader import MediaUploader, MediaUploadRequest, get_media_variants
from common.media.storage import DataStoreBucketStorage
from common.media.s3_paths import get_s3_paths

logger = logging.getLogger(__name__)
settings = get_settings()


async def upload_post_media(
    file_data: bytes,
    filename: str,
    media_type: str,
    post_uq_id: str,
    user_id: int,
    organization_id: Optional[int] = None
) -> Dict:
    """
    Upload a single media file to S3 and return the URLs.
    
    Args:
        file_data: Raw file bytes
        filename: Original filename
        media_type: Type of media (image, video, document, etc.)
        post_uq_id: Unique post ID to isolate media per post
        user_id: User ID
        organization_id: Optional organization ID
    
    Returns:
        Dictionary with media URLs and metadata
    
    Raises:
        Exception if upload fails
    """
    # Build base path with post_uq_id to isolate each post's media
    # For org posts: org/{org_id}/{post_uq_id}/{user_id} - allows easy cleanup when user changes
    # For user posts: {user_id}/{post_uq_id}
    if organization_id:
        base_path = get_s3_paths("social_org_post", org_id=organization_id, post_uq_id=post_uq_id, user_id=user_id).base_path
    else:
        base_path = get_s3_paths("social_user_post", user_id=user_id, post_uq_id=post_uq_id).base_path
    
    # Create uploader
    uploader = MediaUploader()
    
    # Create a mock UploadFile from bytes
    from fastapi import UploadFile
    from io import BytesIO
    
    file_like = BytesIO(file_data)
    upload_file = UploadFile(file=file_like, filename=filename)
    
    # Configure upload based on media type
    if media_type == "image":
        media_category = "gallery"

        # Image with variants
        request = MediaUploadRequest(
            file=upload_file,
            media_type="image",
            base_path=base_path,
            media_category=media_category
        )

        results = await uploader.upload_single(request)

        # Derive width/height from the processed (resized) image so metadata
        # reflects what is actually stored, not the original raw dimensions.
        # Simulate the same thumbnail() call that process_image performs,
        # using the configured size for the "original" variant — no hardcoding.
        original_variant = next(
            (v for v in get_media_variants(media_category, "image") if v.name == "original"),
            None
        )
        if original_variant:
            _img = Image.open(BytesIO(file_data))
            _img.thumbnail(original_variant.size, Image.Resampling.LANCZOS)
            width, height = _img.size
        else:
            width, height = None, None

        file_size = results.results["original"].file_size
        mime_type = results.results["original"].mime_type  # set by uploader during processing
        
        return {
            "media_original_url": results.variant_urls["original"],
            "media_thumbnail_url": results.variant_urls["thumbnail"],
            "media_medium_url": results.variant_urls["medium"],
            "file_size": file_size,
            "mime_type": mime_type,
            "width": width,
            "height": height,
        }
    
    else:
        # Other media types (video, document)
        request = MediaUploadRequest(
            file=upload_file,
            media_type=media_type,
            base_path=base_path
        )
        
        results = await uploader.upload_single(request)
        
        return {
            "media_original_url": results.variant_urls["original"],
            "media_thumbnail_url": None,
            "media_medium_url": None,
            "file_size": results.results["original"].file_size,
            "mime_type": results.results["original"].mime_type,
            "width": None,
            "height": None,
        }


def cleanup_uploaded_media(uploaded_media: List[Dict]):
    """
    Clean up uploaded media files from S3 (used when post creation fails).
    
    Args:
        uploaded_media: List of uploaded media dictionaries with S3 key URLs
    """
    if not uploaded_media:
        return
    
    storage = DataStoreBucketStorage()
    
    # Extract S3 keys from uploaded media (already in S3 key format)
    keys_to_delete = []
    for media in uploaded_media:
        urls = [
            media.get("media_original_url"),
            media.get("media_thumbnail_url"),
            media.get("media_medium_url")
        ]
        keys_to_delete.extend(url for url in urls if url)
    
    if keys_to_delete:
        logger.info(f"Cleaning up {len(keys_to_delete)} objects for failed post creation")
        storage.delete_objects(keys_to_delete)
