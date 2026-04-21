"""
Unit tests for handler_profile_user_get_info

Key behaviours under test
--------------------------
1. Owner (user_id only, no profile_id) → returns full profile
2. Public viewer → public profile visible, returns data
3. Public viewer → private profile → returns "User not found" (not "not visible")
4. Unknown profile_id → returns error
5. Kitsa admin → can see private profiles
6. QR code is auto-generated when missing

Address storage note
--------------------
Addresses are stored in `users.user_contact` (UserContact model), NOT a
separate user_address table. The handler reads them via a separate query on
UserContact keyed by user_id.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../.."))

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from tests.conftest import make_mock_db, make_scalar_result, make_all_result, make_user, make_user_profile, make_user_contact


# ---------------------------------------------------------------------------
# Helpers to set up the DB mock for the 4-query pattern in the handler:
# User → UserProfile → UserContact → Organization memberships (.all())
# ---------------------------------------------------------------------------

def _setup_db(db, user=None, profile=None, contact=None, public_orgs=None):
    """Configure db.execute to return the right mocks in call order."""
    results = [
        make_scalar_result(user),
        make_scalar_result(profile),
        make_scalar_result(contact),
        make_all_result(public_orgs or []),
    ]
    db.execute = AsyncMock(side_effect=results)
    return db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_owner_gets_own_profile():
    """Owner (user_id matches, no profile_id) receives their full profile."""
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    user    = make_user(id=5, qr_code_url="https://cdn.example.com/qr.png")
    profile = make_user_profile(user_id=5, is_profile_visible=True)
    contact = make_user_contact(user_id=5, city="San Francisco", country="USA")
    db      = _setup_db(make_mock_db(), user=user, profile=profile, contact=contact)

    with patch("common.utils.config_settings.get_settings") as mock_settings:
        mock_settings.return_value.s3_key_to_datastore_url = lambda x: x
        result = await handler(UserDetailRequest(user_id=5), db)

    assert result.status.value == "success"
    assert result.data["user_id"] == 5
    assert result.data["city"] == "San Francisco"


@pytest.mark.asyncio
async def test_public_viewer_sees_visible_profile():
    """Authenticated visitor reads a public profile by profile_id."""
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    user    = make_user(id=10, profile_id="jane-doe", qr_code_url="qr")
    profile = make_user_profile(user_id=10, is_profile_visible=True)
    contact = make_user_contact(user_id=10)
    db      = _setup_db(make_mock_db(), user=user, profile=profile, contact=contact)

    with patch("common.utils.config_settings.get_settings") as mock_settings:
        mock_settings.return_value.s3_key_to_datastore_url = lambda x: x
        result = await handler(UserDetailRequest(user_id=99, profile_id="jane-doe"), db)

    assert result.status.value == "success"
    assert result.data["profile_id"] == "jane-doe"


@pytest.mark.asyncio
async def test_private_profile_returns_not_found_not_not_visible():
    """
    Accessing a private profile must say 'User not found', NOT 'User profile
    is not visible' — mirrors org handler behaviour and avoids leaking
    profile existence.
    """
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    user    = make_user(id=10, profile_id="secret-user", qr_code_url="qr")
    profile = make_user_profile(user_id=10, is_profile_visible=False)

    # DB: user found, profile found (private), contact not reached
    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),
        make_scalar_result(profile),
        make_scalar_result(None),   # contact (not reached in this branch)
    ])

    with patch("profiles.user.info.handler_profile_user_get_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(UserDetailRequest(user_id=99, profile_id="secret-user"), db)

    assert result.status.value == "error"
    assert "not found" in result.message.lower()
    assert "not visible" not in result.message.lower()


@pytest.mark.asyncio
async def test_unknown_profile_id_returns_error():
    """Looking up a non-existent profile_id returns an error response."""
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))

    result = await handler(UserDetailRequest(user_id=1, profile_id="nobody"), db)

    assert result.status.value == "error"
    assert "not found" in result.message.lower()


@pytest.mark.asyncio
async def test_kitsa_admin_sees_private_profile():
    """A Kitsa admin can read a private profile."""
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    user    = make_user(id=10, profile_id="hidden-user", qr_code_url="qr")
    profile = make_user_profile(user_id=10, is_profile_visible=False)
    contact = make_user_contact(user_id=10)
    db      = _setup_db(make_mock_db(), user=user, profile=profile, contact=contact)

    with patch("profiles.user.info.handler_profile_user_get_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=True)), \
         patch("common.utils.config_settings.get_settings") as mock_settings:
        mock_settings.return_value.s3_key_to_datastore_url = lambda x: x
        result = await handler(UserDetailRequest(user_id=777, profile_id="hidden-user"), db)

    assert result.status.value == "success"
    assert result.data["user_id"] == 10


@pytest.mark.asyncio
async def test_qr_code_is_generated_when_missing():
    """If user.qr_code_url is None, the handler generates and persists one."""
    from profiles.user.info.handler_profile_user_get_info import handler, UserDetailRequest

    user         = make_user(id=3, qr_code_url=None)
    user.user_uq_id = "ku-newuser1"
    profile      = make_user_profile(user_id=3, is_profile_visible=True)
    contact      = make_user_contact(user_id=3)
    db           = _setup_db(make_mock_db(), user=user, profile=profile, contact=contact)

    fake_qr_url = "https://cdn.example.com/qr/new.png"

    with patch("common.media.qrcode.generate_qr_code",
               new=AsyncMock(return_value=fake_qr_url)), \
         patch("common.utils.config_settings.get_settings") as mock_settings:
        mock_settings.return_value.s3_key_to_datastore_url = lambda x: x
        result = await handler(UserDetailRequest(user_id=3), db)

    assert result.status.value == "success"
    assert result.data["qr_code_url"] == fake_qr_url
    db.commit.assert_awaited_once()
