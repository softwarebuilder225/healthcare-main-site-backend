"""
Unit tests for kitsa_admin handler_update_user

This handler was updated as part of the org-parity refactoring to add:
  1. Slug format validation (alphanumeric / hyphens / underscores only)
  2. Uniqueness check (reject if another user already owns the slug)

Both new behaviours are covered by the tests below. The test suite also
covers the happy path and existing access-control rules to guard against
regression.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from tests.conftest import make_mock_db, make_scalar_result, make_user, make_user_profile, make_user_contact


def _make_admin(id=1):
    admin = MagicMock()
    admin.id = id
    return admin


# ---------------------------------------------------------------------------
# profile_id slug format validation (NEW — org-parity refactoring)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_invalid_slug_with_special_chars_raises_422():
    """profile_id containing '!' or spaces raises HTTP 422 Unprocessable Entity."""
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user = make_user(id=10, profile_id="old-slug")
    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # target user lookup
        make_scalar_result(None),         # target is not superadmin (is_target_kitsa_admin check)
        make_scalar_result(None),         # admin status query
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])):
        with pytest.raises(HTTPException) as exc_info:
            await handler(
                UpdateUserForm(
                    user_id=1,
                    target_user_id=10,
                    profile_id="invalid slug!"   # invalid characters
                ),
                db
            )

    assert exc_info.value.status_code == 422
    assert "profile id" in exc_info.value.detail.lower() or "alphanumeric" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_slug_with_unicode_raises_422():
    """Unicode characters in profile_id slug raise HTTP 422."""
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user = make_user(id=10, profile_id="old-slug")
    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])):
        with pytest.raises(HTTPException) as exc_info:
            await handler(
                UpdateUserForm(
                    user_id=1,
                    target_user_id=10,
                    profile_id="héllo-wörld"
                ),
                db
            )

    assert exc_info.value.status_code == 422


# ---------------------------------------------------------------------------
# profile_id uniqueness check (NEW — org-parity refactoring)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_duplicate_slug_raises_409_conflict():
    """
    If the requested profile_id is already owned by *another* user, the handler
    raises HTTP 409 Conflict.
    """
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user   = make_user(id=10, profile_id="old-slug")
    conflict_user = make_user(id=99, profile_id="taken-slug")  # owns the slug

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),    # target lookup
        make_scalar_result(conflict_user),  # uniqueness check → conflict!
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])):
        with pytest.raises(HTTPException) as exc_info:
            await handler(
                UpdateUserForm(
                    user_id=1,
                    target_user_id=10,
                    profile_id="taken-slug"
                ),
                db
            )

    assert exc_info.value.status_code == 409
    assert "already in use" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_valid_unique_slug_is_accepted():
    """
    A valid slug that is not already taken updates normally and commits.
    """
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user = make_user(id=10, profile_id="old-slug")
    db = make_mock_db()
    # call order: target lookup, uniqueness check, UPDATE User,
    #             response: get User, get UserProfile, get UserContact
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # target lookup
        make_scalar_result(None),         # uniqueness check → free!
        MagicMock(),                      # UPDATE User SET profile_id (result unused)
        make_scalar_result(target_user),  # SELECT User for response
        make_scalar_result(None),         # SELECT UserProfile for response
        make_scalar_result(None),         # SELECT UserContact for response
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])):
        result = await handler(
            UpdateUserForm(
                user_id=1,
                target_user_id=10,
                profile_id="brand-new-slug"
            ),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# Access control (regression — guard against existing rules breaking)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_non_admin_caller_raises_403():
    """A regular (non-admin) user calling the admin endpoint raises HTTP 403."""
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user = make_user(id=10, profile_id="target")
    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # target lookup
        make_scalar_result(None),         # target not superadmin
    ])

    # Neither admin nor superadmin
    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (False, False)])):
        with pytest.raises(HTTPException) as exc_info:
            await handler(
                UpdateUserForm(user_id=99, target_user_id=10, name="Hacker"),
                db
            )

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_unknown_target_user_raises_404():
    """If the target user_id doesn't exist, HTTP 404 is raised."""
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))  # user not found

    with pytest.raises(HTTPException) as exc_info:
        await handler(
            UpdateUserForm(user_id=1, target_user_id=9999, name="Ghost"),
            db
        )

    assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Contact-field regression — missing fields must NOT be blanked (was bug)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_admin_update_name_does_not_blank_contact_fields():
    """
    A request that only updates `name` must not overwrite existing phone /
    address data with empty strings.  Previously the handler forced every
    omitted contact field to '' and then always ran an UPDATE — verifying
    that it no longer does so.
    """
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm

    target_user = make_user(id=5, profile_id="slug", user_uq_id="ku-abc12345")
    db = make_mock_db()
    # Only: target lookup, update User SET name, response selects x3
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # target lookup
        MagicMock(),                      # UPDATE User SET name
        make_scalar_result(target_user),  # SELECT User for response
        make_scalar_result(None),         # SELECT UserProfile for response
        make_scalar_result(None),         # SELECT UserContact for response
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])):
        result = await handler(
            UpdateUserForm(user_id=1, target_user_id=5, name="Updated Name"),
            db
        )

    assert result.status.value == "success"
    # Only 5 executes — no contact SELECT/UPDATE happened
    assert db.execute.call_count == 5, (
        "Contact row must not be touched when no contact fields are supplied"
    )


# ---------------------------------------------------------------------------
# Cache invalidation — admin update must evict user-profile & QR caches
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_admin_update_invalidates_user_profile_and_qr_caches():
    """
    After a kitsa-admin update the cached public profile and QR redirect
    for the target user must both be evicted.
    """
    from kitsa_admin.users.write.handler_update_user import handler, UpdateUserForm
    from common.cache.route_cache import _generate_cache_key
    from tests.conftest import FakeRedis

    target_user = make_user(id=5, profile_id="target-slug", user_uq_id="ku-target99")

    fake_redis = FakeRedis()
    info_key = _generate_cache_key(
        "profile/user/info", ["profile_id"], profile_id="target-slug"
    )
    qr_key = _generate_cache_key(
        "profile/user/qr_redirect", ["user_uq_id"], user_uq_id="ku-target99"
    )
    fake_redis.seed(info_key,  {"status": "success"})
    fake_redis.seed(qr_key,    {"redirect_url": "https://kitsa.com/u/target-slug"})

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(target_user),  # target lookup
        MagicMock(),                      # UPDATE User SET name
        make_scalar_result(target_user),  # SELECT User for response
        make_scalar_result(None),         # SELECT UserProfile for response
        make_scalar_result(None),         # SELECT UserContact for response
    ])

    with patch("kitsa_admin.users.write.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(side_effect=[(False, False), (True, False)])), \
         patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(return_value=fake_redis)):
        result = await handler(
            UpdateUserForm(user_id=1, target_user_id=5, name="New Name"),
            db
        )

    assert result.status.value == "success"
    assert not fake_redis.has_key(info_key), \
        "profile/user/info cache must be evicted after admin update"
    assert not fake_redis.has_key(qr_key), \
        "profile/user/qr_redirect cache must be evicted after admin update"
