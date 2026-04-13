"""
Tests for organization/users/handler_update_user

Covers:
  1. Org-admin can update a member's name → success + commit
  2. Non-member target raises 403
  3. Cache invalidation — profile/user/info evicted after update (regression guard)
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from tests.conftest import make_mock_db, make_scalar_result, make_user


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_org_admin_can_update_member_name():
    """Org admin successfully updates a member's display name."""
    from organization.users.handler_update_user import handler, UpdateUserForm

    updated_user = make_user(id=10, profile_id="member-slug", name="New Name")

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(updated_user),  # membership check (.first())
        MagicMock(),                       # UPDATE User SET name
        make_scalar_result(updated_user),  # SELECT User for response
        make_scalar_result(None),          # SELECT UserProfile for response
        make_scalar_result(None),          # SELECT UserContact for response
    ])

    with patch("organization.users.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(return_value=(False, False))), \
         patch("organization.users.handler_update_user.check_org_admin_status",
               new=AsyncMock(return_value=(True, False))):
        result = await handler(
            UpdateUserForm(user_id=1, target_user_id=10, org_id=5, name="New Name"),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_non_member_target_raises_403():
    """
    If the target user is not a member of the active org the handler raises
    HTTP 403 without touching any data.
    """
    from organization.users.handler_update_user import handler, UpdateUserForm

    db = make_mock_db()
    # membership check returns None → not a member
    db.execute = AsyncMock(return_value=make_scalar_result(None))

    with pytest.raises(HTTPException) as exc_info:
        await handler(
            UpdateUserForm(user_id=1, target_user_id=99, org_id=5, name="Hacker"),
            db
        )

    assert exc_info.value.status_code == 403
    db.commit.assert_not_awaited()


# ---------------------------------------------------------------------------
# Cache invalidation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_org_admin_update_invalidates_user_info_cache():
    """
    After an org-admin updates a member, the cached profile/user/info entry
    for that user must be evicted so stale data is not served.
    """
    from organization.users.handler_update_user import handler, UpdateUserForm
    from common.cache.route_cache import _generate_cache_key
    from tests.conftest import FakeRedis

    updated_user = make_user(id=10, profile_id="member-slug")

    fake_redis = FakeRedis()
    info_key = _generate_cache_key(
        "profile/user/info", ["profile_id"], profile_id="member-slug"
    )
    fake_redis.seed(info_key, {"status": "success"})
    assert fake_redis.has_key(info_key), "precondition: stale info key must be seeded"

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(updated_user),  # membership check (.first())
        MagicMock(),                       # UPDATE User SET name
        make_scalar_result(updated_user),  # SELECT User for response + cache param
        make_scalar_result(None),          # SELECT UserProfile for response
        make_scalar_result(None),          # SELECT UserContact for response
    ])

    with patch("organization.users.handler_update_user.check_kitsa_admin_status",
               new=AsyncMock(return_value=(False, False))), \
         patch("organization.users.handler_update_user.check_org_admin_status",
               new=AsyncMock(return_value=(True, False))), \
         patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(return_value=fake_redis)):
        result = await handler(
            UpdateUserForm(user_id=1, target_user_id=10, org_id=5, name="New Name"),
            db
        )

    assert result.status.value == "success"
    assert not fake_redis.has_key(info_key), \
        "profile/user/info cache must be evicted after org-admin update"
