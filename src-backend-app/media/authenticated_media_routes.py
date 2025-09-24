"""
Authenticated Media Routes for CloudFront Integration

This module provides secure media access endpoints that work with CloudFront distribution.
All paths, S3 keys, and bucket configurations are managed through config_settings.py

Features:
- Configurable S3 bucket and CloudFront URLs
- JWT-based authentication and authorization  
- Path validation and security checks
- Consistent error handling
- Cache headers optimized for CloudFront with efficient sharing
- Support for authenticated, org, and private access levels

Access Levels & Cache Sharing:
- /media/authenticated/* - Any logged-in user can access; cache shared among all authenticated users (2h cache)
- /media/org/* - Organization members only; cache shared within same org (1h cache) 
- /media/private/* - Owner-only access; separate cache per user (15min cache)

CloudFront Caching Strategy:
- Authenticated content: Shared cache for all authenticated users (high efficiency)
- Org content: Shared cache per organization (org-level efficiency)
- Private content: User-specific cache (maximum security)
"""

import logging
import boto3
from botocore.exceptions import ClientError, NoCredentialsError
from fastapi import APIRouter, HTTPException, status, Response
from fastapi.responses import StreamingResponse
from typing import Optional
import io
from datetime import datetime, timedelta, timezone

from common.auth.dependencies import CurrentUserContext
from common.utils.config_settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Initialize S3 client with error handling
try:
    s3_client = boto3.client('s3', region_name=settings.ENV_REGION)
except (NoCredentialsError, Exception) as e:
    logger.error(f"Failed to initialize S3 client: {str(e)}")
    s3_client = None

# Create router for authenticated media
authenticated_media_router = APIRouter()

# Path validation patterns from settings
USER_PROFILE_PATH_PREFIX = "user_profile/"
ORG_CONTENT_PATH_PREFIX = "org_content/"
USER_PRIVATE_PATH_PREFIX = "user_private/"

# Security validation helpers
def validate_file_path(file_path: str) -> bool:
    """Validate file path for security (no path traversal)"""
    return not (".." in file_path or file_path.startswith("/"))

def validate_org_content_access(file_path: str, active_org_id: int) -> bool:
    """Validate user can access organization content"""
    if not file_path.startswith(ORG_CONTENT_PATH_PREFIX):
        return True  # Not org content, allow other validation
    
    path_parts = file_path.split("/")
    if len(path_parts) < 2:
        return False
    
    requested_org_id = path_parts[1]
    return str(active_org_id) == requested_org_id

def validate_private_access(file_path: str, user_id: int) -> bool:
    """Validate user can access private content (strict ownership)"""
    if "/" not in file_path:
        return False
    
    path_parts = file_path.split("/")
    
    # Pattern: user_private/{user_id}/...
    if path_parts[0] == USER_PRIVATE_PATH_PREFIX.rstrip('/') and len(path_parts) >= 2:
        requested_user_id = path_parts[1]
        return str(user_id) == requested_user_id
    
    return False

def handle_s3_error(e: ClientError, s3_key: str, operation: str = "accessing") -> HTTPException:
    """Handle S3 errors consistently across all routes"""
    error_code = e.response['Error']['Code']
    if error_code == 'NoSuchKey':
        logger.warning(f"File not found: {s3_key}")
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found"
        )
    elif error_code == 'AccessDenied':
        logger.error(f"S3 access denied for key: {s3_key}")
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to file"
        )
    else:
        logger.error(f"S3 error {operation} {s3_key}: {str(e)}")
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error accessing file"
        )

def check_s3_client() -> None:
    """Check if S3 client is available, raise error if not"""
    if s3_client is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Media service unavailable"
        )

def get_content_type(file_path: str) -> str:
    """Determine content type based on file extension using settings validation"""
    file_lower = file_path.lower()
    
    # Use allowed extensions from settings for validation
    file_ext = None
    for ext in settings.PROFILE_ALLOWED_EXTENSIONS:
        if file_lower.endswith(ext.lower()):
            file_ext = ext.lower()
            break
    
    if file_ext == '.webp':
        return 'image/webp'
    elif file_ext in ['.jpg', '.jpeg']:
        return 'image/jpeg'
    elif file_ext == '.png':
        return 'image/png'
    elif file_ext == '.gif':
        return 'image/gif'
    else:
        return 'application/octet-stream'

def create_cache_headers(access_level: str = "authenticated", s3_etag: Optional[str] = None) -> dict:
    """Create appropriate cache headers for different access levels"""
    # Define cache times based on access level (can be moved to settings later)
    cache_times = {
        "public": 86400,      # 24 hours
        "authenticated": 7200, # 2 hours  
        "org": 3600,          # 1 hour
        "private": 900        # 15 minutes
    }
    
    max_age_seconds = cache_times.get(access_level, 7200)
    expires = datetime.now(timezone.utc) + timedelta(seconds=max_age_seconds)
    
    cache_control = "private, max-age={}".format(max_age_seconds)
    if access_level == "private":
        cache_control += ", must-revalidate"
    
    headers = {
        "Cache-Control": cache_control,
        "Expires": expires.strftime("%a, %d %b %Y %H:%M:%S GMT"),
    }
    
    # Set appropriate Vary headers based on access level
    if access_level == "authenticated":
        # For authenticated content - shared cache, don't vary by cookie
        headers["Vary"] = "Accept-Encoding"
    elif access_level == "org":
        # For org content - vary by org context only
        headers["Vary"] = "X-Org-Context, Accept-Encoding"
    elif access_level == "private":
        # For private content - vary by user context only
        headers["Vary"] = "X-User-Context, Accept-Encoding"
    else:
        # Default case
        headers["Vary"] = "Accept-Encoding"
    
    # Only add ETag if we have a content-based one from S3
    if s3_etag:
        # Remove quotes from S3 ETag and add our own with access level prefix
        clean_etag = s3_etag.strip('"')
        headers["ETag"] = f'"{access_level}-{clean_etag}"'
    
    return headers

@authenticated_media_router.get("/authenticated/{file_path:path}")
async def get_authenticated_media(
    file_path: str,
    user_context: CurrentUserContext
):
    """
    Serve authenticated media files by streaming from S3
    This endpoint validates authentication and streams the file content
    """
    try:
        # Check S3 client availability
        check_s3_client()
        
        # Extract user info for logging/analytics
        user_id = user_context["user_id"]
        
        logger.info(f"User {user_id} requesting authenticated file: {file_path}")
        
        # Basic validation - ensure the file path is safe
        if not validate_file_path(file_path):
            logger.warning(f"Invalid file path attempted: {file_path}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file path"
            )
        
        # Construct the S3 key using config settings
        s3_key = settings.get_authenticated_s3_key(file_path)
        
        # Stream the file from S3
        try:
            response = s3_client.get_object(
                Bucket=settings.DATASTORE_BUCKET,
                Key=s3_key
            )
            
            # Get file content and S3 ETag
            file_content = response['Body'].read()
            s3_etag = response.get('ETag', '')  # S3 provides ETag in response metadata
            
            # Determine content type
            content_type = get_content_type(file_path)
            
            # Create appropriate headers with S3 ETag
            headers = create_cache_headers(access_level="authenticated", s3_etag=s3_etag)
            headers["Content-Type"] = content_type
            headers["Content-Length"] = str(len(file_content))
            # No X-User-Context header - allows cache sharing among all authenticated users
            
            logger.info(f"Successfully served authenticated file: {file_path} ({len(file_content)} bytes)")
            
            # Return the file content with appropriate headers
            return Response(
                content=file_content,
                media_type=content_type,
                headers=headers
            )
            
        except ClientError as e:
            raise handle_s3_error(e, s3_key, "accessing authenticated file")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error serving authenticated media: {str(e)}")


@authenticated_media_router.get("/org/{file_path:path}")
async def get_org_media(
    file_path: str,
    user_context: CurrentUserContext
):
    """
    Serve organization media files
    This endpoint validates authentication and organization membership
    """
    try:
        # Check S3 client availability
        check_s3_client()
        
        # Extract user info for logging/analytics
        user_id = user_context["user_id"]
        active_org_id = user_context.get("active_org_id")
        
        logger.info(f"User {user_id} from org {active_org_id} requesting org file: {file_path}")
        
        # Require active organization context
        if not active_org_id:
            logger.warning(f"User {user_id} attempted to access org media without active org context")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization context required for this resource"
            )
        
        # Basic validation - ensure the file path is safe
        if not validate_file_path(file_path):
            logger.warning(f"Invalid file path attempted: {file_path}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file path"
            )
        
        # For org-specific content, ensure user belongs to the correct org
        if not validate_org_content_access(file_path, active_org_id):
            logger.warning(f"User {user_id} from org {active_org_id} attempted to access unauthorized org content")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization's content"
            )
        
        # Construct the S3 key using config settings
        s3_key = settings.get_org_s3_key(file_path)
        
        # Stream the file from S3
        try:
            response = s3_client.get_object(
                Bucket=settings.DATASTORE_BUCKET,
                Key=s3_key
            )
            
            # Get file content and S3 ETag
            file_content = response['Body'].read()
            s3_etag = response.get('ETag', '')  # S3 provides ETag in response metadata
            
            # Determine content type
            content_type = get_content_type(file_path)
            
            # Create appropriate headers with S3 ETag
            headers = create_cache_headers(access_level="org", s3_etag=s3_etag)
            headers["Content-Type"] = content_type
            headers["Content-Length"] = str(len(file_content))
            headers["X-Org-Context"] = str(active_org_id)  # Enables cache sharing within same org
            
            logger.info(f"Successfully served org file: {file_path} ({len(file_content)} bytes) for org {active_org_id}")
            
            # Return the file content with appropriate headers
            return Response(
                content=file_content,
                media_type=content_type,
                headers=headers
            )
            
        except ClientError as e:
            raise handle_s3_error(e, s3_key, "accessing org file")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error serving org media: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error accessing media file"
        )

@authenticated_media_router.get("/private/{file_path:path}")
async def get_private_media(
    file_path: str,
    user_context: CurrentUserContext
):
    """
    Serve private user media files
    This endpoint validates authentication and ensures user can only access their own private files
    """
    try:
        # Extract user info for logging/analytics
        user_id = user_context["user_id"]
        
        logger.info(f"User {user_id} requesting private file: {file_path}")
        
        # Basic validation - ensure the file path is safe
        if not validate_file_path(file_path):
            logger.warning(f"Invalid file path attempted: {file_path}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file path"
            )
        
        # For private content, ALWAYS enforce user ownership
        if not validate_private_access(file_path, user_id):
            logger.warning(f"User {user_id} attempted to access unauthorized private content")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this private resource"
            )
        
        # Construct the S3 key using config settings
        s3_key = settings.get_private_s3_key(file_path)
        
        # Stream the file from S3
        try:
            response = s3_client.get_object(
                Bucket=settings.DATASTORE_BUCKET,
                Key=s3_key
            )
            
            # Get file content and S3 ETag
            file_content = response['Body'].read()
            s3_etag = response.get('ETag', '')  # S3 provides ETag in response metadata
            
            # Determine content type
            content_type = get_content_type(file_path)
            
            # Create appropriate headers with S3 ETag
            headers = create_cache_headers(access_level="private", s3_etag=s3_etag)
            headers["Content-Type"] = content_type
            headers["Content-Length"] = str(len(file_content))
            headers["X-User-Context"] = str(user_id)  # Ensures user-specific cache isolation
            
            logger.info(f"Successfully served private file: {file_path} ({len(file_content)} bytes) for user {user_id}")
            
            # Return the file content with appropriate headers
            return Response(
                content=file_content,
                media_type=content_type,
                headers=headers
            )
            
        except ClientError as e:
            raise handle_s3_error(e, s3_key, "accessing private file")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error serving private media: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error accessing media file"
        )