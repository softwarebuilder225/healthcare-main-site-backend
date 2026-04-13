"""
Cache invalidation tests for profile photo upload and delete handlers.

After either mutation the cached public user profile (profile/user/info) must
be evicted so stale photo URLs are not served to subsequent GET requests.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from common.cache.route_cache import _generate_cache_key
from tests.conftest import FakeRedis, make_mock_db, make_scalar_result, make_user


def _seeded_redis_with_info_key(profile_id: str) -> tuple[FakeRedis, str]:
    """Return a FakeRedis pre-seeded with the given user's info cache entry."""
    fake_redis = FakeRedis()
    info_key = _generate_cache_key(
        "profile/user/info", ["profile_id"], profile_id=profile_id
    )
    fake_redis.seed(info_key, {"status": "success", "data": {"profile_id": profile_id}})
    return fake_redis, info_key


# ---------------------------------------------------------------------------
# Photo upload invalidation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_photo_upload_invalidates_user_info_cache():
    """
    After a successful photo upload the profile/user/info cache entry for
    that user must be deleted so the new photo URLs are served immediately.
    """
    from profiles.user.profile_photo.handler_profile_user_profile_photo_upload import (
        handler, UserProfilePhotoForm,
    )

    user = make_user(id=7, profile_id="photo-user")
    fake_redis, info_key = _seeded_redis_with_info_key("photo-user")
    assert fake_redis.has_key(info_key), "precondition: info key must be seeded"

    # Stub out the heavy S3 / media-uploader call
    fake_variant_urls = {
        "original":  "s3/original.jpg",
        "thumbnail": "s3/thumb.jpg",
        "medium":    "s3/medium.jpg",
    }
    fake_result_key = MagicMock()
    fake_result_key.s3_key = "s3/original.jpg"
    fake_upload_result = MagicMock()
    fake_upload_result.variant_urls = fake_variant_urls
    fake_upload_result.results = {k: fake_result_key for k in fake_variant_urls}

    from fastapi import UploadFile
    from io import BytesIO
    mock_file = UploadFile(filename="photo.jpg", file=BytesIO(b"fake"))

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),  # SELECT User WHERE id = ?
        MagicMock(),                # UPDATE User SET photo fields
    ])

    with patch(
        "profiles.user.profile_photo.handler_profile_user_profile_photo_upload.MediaUploader"
    ) as MockUploader, \
         patch(
        "profiles.user.profile_photo.handler_profile_user_profile_photo_upload.get_s3_paths"
    ) as mock_s3_paths, \
         patch(
        "profiles.user.profile_photo.handler_profile_user_profile_photo_upload.settings"
    ) as mock_settings_obj, \
         patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(return_value=fake_redis)):

        mock_uploader_instance = MagicMock()
        mock_uploader_instance.upload_single = AsyncMock(return_value=fake_upload_result)
        mock_uploader_instance.cleanup_old_media = MagicMock()
        MockUploader.return_value = mock_uploader_instance
        mock_s3_paths.return_value.base_path = "users/7/photos"
        mock_s3_paths.return_value.scan_prefix = "users/7/photos/"
        mock_settings_obj.s3_key_to_datastore_url = lambda x: f"https://cdn/{x}"

        result = await handler(
            UserProfilePhotoForm(user_id=7, file=mock_file),
            db
        )

    assert result.status.value == "success"
    assert not fake_redis.has_key(info_key), \
        "profile/user/info cache must be evicted after photo upload"


# ---------------------------------------------------------------------------
# Photo delete invalidation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_photo_delete_invalidates_user_info_cache():
    """
    After a successful photo delete the profile/user/info cache entry for
    that user must be deleted so callers no longer see the old photo URLs.
    """
    from profiles.user.profile_photo.handler_profile_user_profile_photo_delete import handler

    user = make_user(
        id=8, profile_id="photo-user-del",
        profile_photo_original_url="s3/old.jpg",
    )
    fake_redis, info_key = _seeded_redis_with_info_key("photo-user-del")
    assert fake_redis.has_key(info_key), "precondition: info key must be seeded"

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),  # SELECT User WHERE id = ?
        MagicMock(),                # UPDATE User SET photo fields = None
    ])

    with patch(
        "profiles.user.profile_photo.handler_profile_user_profile_photo_delete.MediaUploader"
    ) as MockUploader, \
         patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(return_value=fake_redis)):

        mock_uploader_instance = MagicMock()
        mock_uploader_instance.cleanup_old_media = MagicMock(return_value=True)
        MockUploader.return_value = mock_uploader_instance

        result = await handler(user_id=8, db=db)

    assert result.status.value == "success"
    assert not fake_redis.has_key(info_key), \
        "profile/user/info cache must be evicted after photo delete"
