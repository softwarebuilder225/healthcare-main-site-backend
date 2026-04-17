from fastapi import APIRouter, UploadFile, File, Query

from common.db.dependencies import DBSession
from common.auth.dependencies import CurrentUserContext, OptionalUserContext
from common.security import with_rate_limit
from common.cache.route_cache import with_cache, with_cache_invalidation, with_redirect_cache, invalidate_cache_for_entities


# -----------------------
# PROFILE - USERS
# -----------------------

from profiles.user.info.handler_profile_user_get_info           import handler as handler_get_user_info,        UserDetailRequest
from profiles.user.info.handler_profile_user_get_profile_id     import handler as handler_get_user_profile_id,  UserProfileIdRequest
from profiles.user.info.handler_profile_user_update_info        import handler as handler_update_user_info,     UpdateUserInfoForm
from profiles.user.info.handler_profile_user_update_location    import handler as handler_update_user_location, UpdateUserLocationForm
from profiles.user.info.handler_profile_user_update_profile_id  import handler as handler_update_user_profile_id, UpdateUserProfileIdForm

from profiles.user.qa.handler_profile_user_get_qa       import handler as handler_get_user_qa,    UserDataDisplayRequest
from profiles.user.qa.handler_profile_user_get_qa_def   import handler as handler_get_user_qa_def, QuestionDefinitionsRequest as UserQuestionDefinitionsRequest
from profiles.user.qa.handler_profile_user_update_qa    import handler as handler_update_user_qa,  UpdateUserQAForm

from profiles.user.profile_photo.handler_profile_user_profile_photo_upload  import handler as handler_upload_user_profile_photo, UserProfilePhotoForm
from profiles.user.profile_photo.handler_profile_user_profile_photo_delete  import handler as handler_delete_user_profile_photo

from profiles.common.qr_code.handler_qr_redirect import handler as handler_qr_redirect, QRRedirectRequest
from profiles.user.orgs.handler_profile_user_get_public_orgs import handler as handler_get_user_public_orgs, UserPublicOrgsRequest

# Create router for user profile management
profile_user_router = APIRouter()


# -----------------------------------------
# QR Code Redirect
# -----------------------------------------

@with_rate_limit(requests=100, window=60)
@profile_user_router.get("/qru/{user_uq_id}", summary="Redirect user QR code to profile")
@with_redirect_cache(key="profile/user/qr_redirect", invalidation_keys=["user_uq_id"], ttl=432000)
async def redirect_user_qr_code(
    user_uq_id: str,
    db: DBSession
):
    """
    Redirect user QR code URL to the user's profile page.

    **Public Access:**
    - No authentication required
    - Used when scanning user QR codes

    **Parameters:**
    - **user_uq_id**: Unique user ID (e.g., 'ku-12345678')

    **Returns:**
    - HTTP 301 redirect to ``/u/{profile_id}``
    - HTTP 404 if user not found
    """
    request = QRRedirectRequest(profile_type="user", unique_id=user_uq_id)
    return await handler_qr_redirect(request, db)


# -----------------------------------------
# User Info
# -----------------------------------------

@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/info", summary="Get own user detail information")
@with_cache(key="profile/user/own_info", invalidation_keys=["user_id"])
async def get_own_user_detail_info(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get the current authenticated user's own profile information.

    **Permissions Required:**
    - Must be authenticated
    """
    request = UserDetailRequest(user_id=user_context["user_id"])
    return await handler_get_user_info(request, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.put("/info", summary="Update own user basic information")
@with_cache_invalidation(keys=["profile/user/own_info"], invalidation_keys=["user_id"])
async def update_own_user_info(
    user_context: CurrentUserContext,
    info_data: UpdateUserInfoForm,
    db: DBSession
):
    """
    Update the current authenticated user's own basic information.

    **Permissions Required:**
    - Must be authenticated

    **Fields (all optional):**
    - **name**: Display name
    - **date_of_birth**: Must be 18+
    - **company_name**: Company or organisation name
    - **is_profile_visible**: Whether the profile is publicly visible

    **Returns:**
    Confirmation of update.
    """
    info_data.user_id = user_context["user_id"]
    result = await handler_update_user_info(info_data, db)
    # The public /{profile_id}/detail/info cache is keyed by profile_id, not user_id.
    # Invalidate it separately so both cache entries are always kept in sync.
    if info_data.profile_id:
        await invalidate_cache_for_entities(
            keys=["profile/user/info"],
            invalidation_params={"profile_id": info_data.profile_id},
        )
    return result


@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/{profile_id}/orgs", summary="Get public org memberships for a user")
async def get_user_public_orgs(
    profile_id: str,
    db: DBSession
):
    """
    Get publicly-visible org affiliations for a user profile.

    **Public Access:**
    - No authentication required

    **Parameters:**
    - **profile_id**: URL slug identifying the user

    **Returns:**
    List of orgs the user has marked as public on their profile.
    """
    request = UserPublicOrgsRequest(profile_id=profile_id)
    return await handler_get_user_public_orgs(request, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/{profile_id}/detail/info", summary="Get user detail information")
@with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
async def get_user_detail_info(
    profile_id: str,
    user_context: OptionalUserContext,
    db: DBSession
):
    """
    Get detailed information about a user including profile photo and contact info.

    **Public Access:**
    - No authentication required; private profiles return 'not found'

    **Parameters:**
    - **profile_id**: URL slug identifying the user

    **Returns:**
    User profile detail including name, photos, contact, and visibility.
    """
    request = UserDetailRequest(profile_id=profile_id)
    request.user_id = user_context["user_id"] if user_context else None
    return await handler_get_user_info(request, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/{user_id}/profile_id", summary="Get user profile_id from user ID")
async def get_user_profile_id(
    user_id: int,
    user_context: OptionalUserContext,
    db: DBSession
):
    """
    Get user profile_id and user_uq_id from user_id.

    **Public Access:**
    - No authentication required

    **Parameters:**
    - **user_id**: Numeric user ID

    **Returns:**
    profile_id and user_uq_id for URL construction.
    """
    request = UserProfileIdRequest(user_id=user_id)
    return await handler_get_user_profile_id(request, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.put("/{profile_id}/info", summary="Update user basic information")
@with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
async def update_user_info(
    profile_id: str,
    user_context: CurrentUserContext,
    info_data: UpdateUserInfoForm,
    db: DBSession
):
    """
    Update basic user information (name, date of birth, company, visibility).

    **Permissions Required:**
    - Must be the profile owner or a Kitsa admin

    **Fields (all optional):**
    - **name**: Display name
    - **date_of_birth**: Must be 18+
    - **company_name**: Company or organisation name
    - **is_profile_visible**: Whether the profile is publicly visible

    **Returns:**
    Confirmation of update.
    """
    info_data.user_id    = user_context["user_id"]
    info_data.profile_id = profile_id
    return await handler_update_user_info(info_data, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.put("/{profile_id}/location", summary="Update user location")
@with_cache_invalidation(keys=["profile/user/info", "profile/user/location"], invalidation_keys=["profile_id"])
async def update_user_location(
    profile_id: str,
    user_context: CurrentUserContext,
    location_data: UpdateUserLocationForm,
    db: DBSession
):
    """
    Update user location and contact information.

    **Permissions Required:**
    - Must be the profile owner or a Kitsa admin

    **Location Fields (all optional):**
    - **phone_primary**: Primary phone number
    - **address_line1**, **address_line2**: Street address
    - **city**, **state**, **postal_code**: City/state/ZIP
    - **country**: ISO 3166-1 alpha-3 code (e.g. USA)

    **Returns:**
    Confirmation of update.
    """
    location_data.user_id    = user_context["user_id"]
    location_data.profile_id = profile_id
    return await handler_update_user_location(location_data, db)


@with_rate_limit(requests=20, window=60)
@profile_user_router.put("/{profile_id}/profile-id", summary="Update user profile ID (URL slug)")
@with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
async def update_user_profile_id(
    profile_id: str,
    user_context: CurrentUserContext,
    profile_id_data: UpdateUserProfileIdForm,
    db: DBSession
):
    """
    Update the URL slug (profile_id) for the user.

    **Permissions Required:**
    - Must be the profile owner or a Kitsa admin

    **Parameters:**
    - **profile_id**: New profile ID (must be unique, alphanumeric/hyphens/underscores only)

    **Returns:**
    Confirmation with old and new profile_id.
    """
    profile_id_data.user_id            = user_context["user_id"]
    profile_id_data.current_profile_id = profile_id
    return await handler_update_user_profile_id(profile_id_data, db)


# -----------------------------------------
# User Profile Photo
# -----------------------------------------

@with_rate_limit(requests=50, window=60)
@profile_user_router.put("/photo", summary="Upload user profile photo")
async def upload_user_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession,
    file: UploadFile = File(...)
):
    """
    Upload or replace the current user's profile photo.

    **Permissions Required:**
    - Must be authenticated

    **Returns:**
    URLs for original, thumbnail, and medium variants.
    """
    photo_data = UserProfilePhotoForm(user_id=user_context["user_id"], file=file)
    return await handler_upload_user_profile_photo(photo_data, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.delete("/photo", summary="Delete user profile photo")
async def delete_user_profile_photo(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Permanently delete the current user's profile photo.

    **Permissions Required:**
    - Must be authenticated
    """
    return await handler_delete_user_profile_photo(user_context["user_id"], db)


# -----------------------------------------
# User Questions & Answers
# -----------------------------------------

@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/qa", summary="Get own user Q&A data")
@with_cache(key="profile/user/qa", invalidation_keys=["user_id"])
async def get_own_user_qa(
    user_context: CurrentUserContext,
    db: DBSession
):
    """
    Get current user's Q&A data organised by groups.

    **Permissions Required:**
    - Must be authenticated
    """
    request = UserDataDisplayRequest(user_id=user_context["user_id"])
    return await handler_get_user_qa(request, db)


@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/qa/def", summary="Get question definitions for user Q&A form")
@with_cache(key="profile/user/qa_def", invalidation_keys=["user_id"])
async def get_user_qa_definitions(
    user_context: CurrentUserContext,
    db: DBSession,
    include_inactive: bool = Query(False, description="Include inactive questions")
):
    """
    Get question definitions to populate the user Q&A edit form.

    **Permissions Required:**
    - Must be authenticated
    """
    request = UserQuestionDefinitionsRequest(include_inactive=include_inactive)
    return await handler_get_user_qa_def(request, db)


# NOTE: /qa/{profile_id} must come AFTER /qa and /qa/def to avoid shadowing.
@with_rate_limit(requests=50, window=60)
@profile_user_router.get("/qa/{profile_id}", summary="Get another user's Q&A data")
async def get_user_qa_by_profile_id(
    profile_id: str,
    user_context: OptionalUserContext,
    db: DBSession
):
    """
    Get another user's Q&A data by profile_id.

    **Public Access:**
    - No authentication required; private profiles return 'not found'.
    """
    request = UserDataDisplayRequest(
        user_id=user_context["user_id"] if user_context else None,
        profile_id=profile_id,
    )
    return await handler_get_user_qa(request, db)


@with_rate_limit(requests=30, window=60)
@profile_user_router.put("/qa", summary="Update user Q&A data")
@with_cache_invalidation(keys=["profile/user/qa"], invalidation_keys=["user_id"])
async def update_user_qa(
    user_context: CurrentUserContext,
    qa_data: UpdateUserQAForm,
    db: DBSession
):
    """
    Update current user's Q&A answers.

    **Permissions Required:**
    - Must be authenticated
    """
    qa_data.user_id = user_context["user_id"]
    return await handler_update_user_qa(qa_data, db)


