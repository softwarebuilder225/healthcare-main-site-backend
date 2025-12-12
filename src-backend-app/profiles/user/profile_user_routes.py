from fastapi import APIRouter, UploadFile, File, Depends

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext
from common.security import with_rate_limit


# -----------------------
# PROFILE - USERS
# -----------------------

from profiles.user.info.handler_get_user_profile          import handler as get_user_profile_handler
from profiles.user.info.handler_put_user_profile          import handler as put_user_profile_handler, UserProfileContactForm
from profiles.user.info.handler_put_user_profile_photo    import handler as put_user_profile_photo_handler, UserProfilePhotoForm
from profiles.user.info.handler_delete_user_profile_photo import handler as delete_user_profile_photo_handler


# Create router for user profile management
profile_user_router = APIRouter()


# -----------------------------------------
# User Profile Info
# -----------------------------------------

@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_user_router.get("/profile", summary="Get user profile information")
async def get_user_profile(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get current user's profile information.
    
    **Permissions Required:**
    - Must be authenticated
    
    **Returns:**
    User profile information including:
    - Basic user details (name, email)
    - Contact information
    - Profile photo URLs
    - Account settings
    """
    user_id = user_context["user_id"]
    return await get_user_profile_handler(user_id, db)


@with_rate_limit(requests=50, window=60)  # 50 profile updates per minute
@profile_user_router.put("/profile", summary="Update user profile information")
async def update_user_profile(
    user_context: CurrentUserContext,
    profile_data: UserProfileContactForm,
    db: DBSession
):
    """
    Update current user's profile information.
    
    **Permissions Required:**
    - Must be authenticated
    
    **Updatable Fields:**
    - **first_name**: User's first name
    - **last_name**: User's last name
    - **phone**: Contact phone number
    - **bio**: User biography/description
    - **location**: User location
    - **website**: Personal website URL
    - Other contact and preference fields
    
    **Returns:**
    Updated user profile information
    """
    user_id = user_context["user_id"]
    profile_data.user_id = user_id
    return await put_user_profile_handler(profile_data, db)


# -----------------------------------------
# User Profile Photo
# -----------------------------------------

@with_rate_limit(requests=50, window=60)  # 50 photo uploads per minute
@profile_user_router.put("/photo", summary="Upload user profile photo")
async def upload_user_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession,
    file: UploadFile = File(...)
):
    """
    Upload or update current user's profile photo.
    
    **Permissions Required:**
    - Must be authenticated
    
    **Parameters:**
    - **file**: Image file to upload (JPEG, PNG, etc.)
    
    **Features:**
    - Automatically generates thumbnail and optimized versions
    - Replaces existing profile photo if one exists
    - Supports common image formats
    
    **Returns:**
    URLs for the uploaded profile photo (original, thumbnail, medium)
    """
    user_id = user_context["user_id"]
    
    # Create form data following the consistent pattern
    photo_data = UserProfilePhotoForm(
        user_id=user_id,
        file=file
    )
    
    return await put_user_profile_photo_handler(photo_data, db)


@with_rate_limit(requests=50, window=60)  # 50 photo deletions per minute
@profile_user_router.delete("/photo", summary="Delete user profile photo")
async def delete_user_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Delete current user's profile photo.
    
    **Permissions Required:**
    - Must be authenticated
    
    **Warning:**
    This will permanently delete the user's profile photo.
    This action cannot be undone.
    
    **Returns:**
    Confirmation of deletion
    """
    user_id = user_context["user_id"]
    return await delete_user_profile_photo_handler(user_id, db)
