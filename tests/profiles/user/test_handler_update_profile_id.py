"""
Unit tests for handler_profile_user_update_profile_id

Key behaviours under test
--------------------------
1. Owner updates their own profile_id to a valid unique slug → success
2. Invalid slug (special characters) → Pydantic ValidationError raised
3. Requested slug already taken by another user → soft error
4. Non-owner non-admin → permission error
5. Unknown current profile_id → not-found error
6. Kitsa admin can update any profile_id
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pydantic import ValidationError

from tests.conftest import make_mock_db, make_scalar_result, make_user


@pytest.mark.asyncio
async def test_owner_updates_own_profile_id_successfully():
    """Owner changes their slug to a brand-new unique value."""
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm

    existing_user = make_user(id=5, profile_id="old-slug")
    updated_user  = make_user(id=5, profile_id="new-slug", user_uq_id="ku-abc12345")

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(existing_user),  # find user by current_profile_id
        make_scalar_result(None),           # uniqueness check → not taken
        make_scalar_result(None),           # admin check query (handled inside check_kitsa_admin_superadmin)
        make_scalar_result(updated_user),   # re-fetch after update
    ])

    with patch("profiles.user.info.handler_profile_user_update_profile_id.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserProfileIdForm(
                user_id=5,
                current_profile_id="old-slug",
                profile_id="new-slug"
            ),
            db
        )

    assert result.status.value == "success"
    assert result.data["new_profile_id"] == "new-slug"
    assert result.data["old_profile_id"] == "old-slug"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_invalid_slug_raises_validation_error():
    """Slugs containing special chars (e.g. '!', '@') fail Pydantic validation."""
    from profiles.user.info.handler_profile_user_update_profile_id import UpdateUserProfileIdForm

    with pytest.raises(ValidationError) as exc_info:
        UpdateUserProfileIdForm(
            user_id=1,
            current_profile_id="old-slug",
            profile_id="invalid slug!"      # spaces and ! are forbidden
        )
    assert "profile" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_slug_with_unicode_raises_validation_error():
    """Unicode characters are not allowed in profile_id slugs."""
    from profiles.user.info.handler_profile_user_update_profile_id import UpdateUserProfileIdForm

    with pytest.raises(ValidationError):
        UpdateUserProfileIdForm(
            user_id=1,
            current_profile_id="old-slug",
            profile_id="héllo-wörld"
        )


@pytest.mark.asyncio
async def test_duplicate_slug_returns_soft_error():
    """If the new slug is already owned by another user, return an error (no commit)."""
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm

    existing_user   = make_user(id=5, profile_id="my-slug")
    conflict_user   = make_user(id=99, profile_id="taken-slug")  # already owns the slug

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(existing_user),  # find user by current_profile_id
        make_scalar_result(conflict_user),  # uniqueness check → taken!
    ])

    with patch("profiles.user.info.handler_profile_user_update_profile_id.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserProfileIdForm(
                user_id=5,
                current_profile_id="my-slug",
                profile_id="taken-slug"
            ),
            db
        )

    assert result.status.value == "error"
    assert "already in use" in result.message.lower()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_owner_non_admin_is_rejected():
    """A different user who is not admin cannot update someone else's slug."""
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm

    target_user = make_user(id=10, profile_id="target-slug")

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # find target user
        make_scalar_result(None),         # uniqueness check → not taken
    ])

    with patch("profiles.user.info.handler_profile_user_update_profile_id.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserProfileIdForm(
                user_id=99,             # caller is NOT user 10
                current_profile_id="target-slug",
                profile_id="new-name"
            ),
            db
        )

    assert result.status.value == "error"
    assert "permission" in result.message.lower()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_unknown_current_profile_id_returns_error():
    """If the current_profile_id doesn't match any user, return a not-found error."""
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))  # user not found

    result = await handler(
        UpdateUserProfileIdForm(
            user_id=1,
            current_profile_id="ghost",
            profile_id="new-name"
        ),
        db
    )

    assert result.status.value == "error"
    assert "not found" in result.message.lower()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_kitsa_admin_can_update_any_slug():
    """Kitsa admin bypasses the ownership check and updates any user's slug."""
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm

    target_user   = make_user(id=10, profile_id="target-slug")
    updated_user  = make_user(id=10, profile_id="admin-picked", user_uq_id="ku-abc12345")

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # find user by current_profile_id
        make_scalar_result(None),         # uniqueness check → not taken
        MagicMock(),                      # UPDATE User SET profile_id (result unused)
        make_scalar_result(updated_user), # re-fetch after update
    ])

    with patch("profiles.user.info.handler_profile_user_update_profile_id.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=True)):
        result = await handler(
            UpdateUserProfileIdForm(
                user_id=777,            # admin, not the owner
                current_profile_id="target-slug",
                profile_id="admin-picked"
            ),
            db
        )

    assert result.status.value == "success"
    assert result.data["new_profile_id"] == "admin-picked"
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# Cache invalidation — QR redirect must be evicted on slug change
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_slug_update_invalidates_qr_redirect_cache():
    """
    After a slug change the QR-redirect cache entry for that user must be
    evicted so the QR code no longer redirects to the old profile URL.
    """
    from profiles.user.info.handler_profile_user_update_profile_id import handler, UpdateUserProfileIdForm
    from common.cache.route_cache import _generate_cache_key
    from tests.conftest import FakeRedis

    target_user  = make_user(id=10, profile_id="old-slug", user_uq_id="ku-target01")
    updated_user = make_user(id=10, profile_id="new-slug", user_uq_id="ku-target01")

    fake_redis = FakeRedis()
    qr_key = _generate_cache_key(
        "profile/user/qr_redirect", ["user_uq_id"], user_uq_id="ku-target01"
    )
    fake_redis.seed(qr_key, {"redirect_url": "https://kitsa.com/u/old-slug"})
    assert fake_redis.has_key(qr_key), "precondition: stale QR key must be seeded"

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),   # find user by current_profile_id
        make_scalar_result(None),          # uniqueness check → not taken
        MagicMock(),                       # UPDATE User SET profile_id
        make_scalar_result(updated_user),  # re-fetch for response
    ])

    with patch("profiles.user.info.handler_profile_user_update_profile_id.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)), \
         patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(return_value=fake_redis)):
        result = await handler(
            UpdateUserProfileIdForm(
                user_id=10,
                current_profile_id="old-slug",
                profile_id="new-slug"
            ),
            db
        )

    assert result.status.value == "success"
    assert not fake_redis.has_key(qr_key), \
        "QR redirect cache must be evicted after slug change"
