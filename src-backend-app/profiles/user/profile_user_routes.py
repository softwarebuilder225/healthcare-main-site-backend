from fastapi import APIRouter, UploadFile, File, Depends, Query

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext
from common.security import with_rate_limit
from common.cache.route_cache import with_cache, with_cache_invalidation


# -----------------------
# PROFILE - USERS
# -----------------------

from profiles.user.info.handler_get_user_profile          import handler as get_user_profile_handler, GetProfileForm
from profiles.user.info.handler_put_user_profile          import handler as put_user_profile_handler, UserProfileContactForm
from profiles.user.info.handler_put_user_profile_photo    import handler as put_user_profile_photo_handler, UserProfilePhotoForm
from profiles.user.info.handler_delete_user_profile_photo import handler as delete_user_profile_photo_handler

from profiles.user.qa.handler_profile_user_get_qa         import handler as handler_get_user_qa, UserDataDisplayRequest
from profiles.user.qa.handler_profile_user_get_qa_def     import handler as handler_get_user_qa_def, QuestionDefinitionsRequest as UserQuestionDefinitionsRequest
from profiles.user.qa.handler_profile_user_update_qa      import handler as handler_update_user_qa, UpdateUserQAForm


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
    request = GetProfileForm(user_id=user_context["user_id"], is_owner=True)
    return await get_user_profile_handler(request, db)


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


# -----------------------------------------
# User Questions & Answers
# -----------------------------------------


# Get User Q&A Answers Data
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_user_router.get("/qa", summary="Get user Q&A data")
@with_cache(key="profile/user/qa", invalidation_keys=["user_id"])
async def get_user_qa(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get current user's Q&A data organized by groups.

    **Permissions Required:**
    - Must be authenticated

    **Returns:**
    Dictionary of group_name: {question_id: value} pairs
    """
    user_id = user_context["user_id"]
    request = UserDataDisplayRequest(user_id=user_id, is_owner=True)
    return await handler_get_user_qa(request, db)


# Get User Q&A Question Definitions
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_user_router.get("/qa/def", summary="Get question definitions for user Q&A form")
@with_cache(key="profile/user/qa_def", invalidation_keys=["user_id"])
async def get_user_qa_definitions(
    user_context: CurrentUserContext,
    db: DBSession,
    include_inactive: bool = Query(False, description="Include inactive questions")
):
    """
    Get question definitions to populate the user Q&A edit form.
    Returns all questions organized by groups with their configuration and allowed values.

    **Permissions Required:**
    - Must be authenticated

    **Parameters:**
    - **include_inactive**: Include inactive questions (default: false)

    **Returns:**
    All question groups and their question definitions
    """
    request = UserQuestionDefinitionsRequest(include_inactive=include_inactive)
    return await handler_get_user_qa_def(request, db)


# Get Another User's Q&A Answers Data
# NOTE: This route must be declared AFTER /qa and /qa/def because /qa/{user_id}
# is a catch-all that would otherwise shadow those static routes.
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_user_router.get("/qa/{user_id}", summary="Get another user's Q&A data")
async def get_user_qa_by_id(
    user_id: int,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get another user's Q&A data organized by groups.

    **Permissions Required:**
    - Must be authenticated

    **Parameters:**
    - **user_id**: The ID of the user whose Q&A data to retrieve

    **Returns:**
    Dictionary of group_name: {question_id: value} pairs
    """
    request = UserDataDisplayRequest(
        user_id=user_id,
        is_owner=(user_id == user_context["user_id"])
    )
    return await handler_get_user_qa(request, db)


# Update User Q&A Answers
@with_rate_limit(requests=50, window=60)  # 50 QA updates per minute
@profile_user_router.put("/qa", summary="Update user Q&A information")
@with_cache_invalidation(keys=["profile/user/qa", "profile/user/qa_def"], invalidation_keys=["user_id"])
async def update_user_qa(
    user_context: CurrentUserContext,
    qa_data: UpdateUserQAForm,
    db: DBSession
):
    """
    Update Q&A information for the current user.

    **Permissions Required:**
    - Must be authenticated

    **Parameters:**
    - **answers**: Dictionary of question_id: answer_value pairs

    **Returns:**
    Summary of updated questions
    """
    qa_data.user_id = user_context["user_id"]
    return await handler_update_user_qa(qa_data, db)


# Get Another User's Profile Info by ID
# NOTE: This route must be declared LAST because /{user_id} is a catch-all
# that would otherwise shadow more specific routes like /qa, /qa/def, etc.
@with_rate_limit(requests=50, window=60)  # 50 requests per minute
@profile_user_router.get("/{user_id}", summary="Get another user's profile information")
async def get_user_profile_by_id(
    user_id: int,
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get another user's profile information by user ID.
    
    **Permissions Required:**
    - Must be authenticated
    
    **Parameters:**
    - **user_id**: The ID of the user whose profile to retrieve
    
    **Returns:**
    User profile information
    """
    request = GetProfileForm(user_id=user_id, is_owner=(user_id == user_context["user_id"]))
    return await get_user_profile_handler(request, db)
