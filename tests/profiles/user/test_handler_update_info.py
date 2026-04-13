"""
Unit tests for handler_profile_user_update_info

Handles: name, date_of_birth, company_name, is_profile_visible.
Uses the User (name) and UserProfile (the rest) models.
Location/address fields are handled by handler_profile_user_update_location
and stored in UserContact (users.user_contact table).
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from tests.conftest import make_mock_db, make_scalar_result, make_user, make_user_profile


@pytest.mark.asyncio
async def test_owner_can_update_name_and_visibility():
    """Owner updating their own name and visibility succeeds."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    user    = make_user(id=5, profile_id="my-slug", name="Old Name")
    profile = make_user_profile(user_id=5, is_profile_visible=False)
    db      = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),    # SELECT User WHERE profile_id = ...
        MagicMock(),                 # UPDATE User SET name (result unused)
        make_scalar_result(profile), # SELECT UserProfile WHERE user_id = ...
        MagicMock(),                 # UPDATE UserProfile SET is_profile_visible (result unused)
    ])

    with patch("profiles.user.info.handler_profile_user_update_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserInfoForm(user_id=5, profile_id="my-slug", name="New Name", is_profile_visible=True),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_owner_non_admin_is_rejected():
    """Another user (not admin) cannot update someone else's profile."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    user = make_user(id=5, profile_id="target-slug")
    db   = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(user))

    with patch("profiles.user.info.handler_profile_user_update_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserInfoForm(user_id=99, profile_id="target-slug", name="Hacker"),
            db
        )

    assert result.status.value == "error"
    assert "permission" in result.message.lower()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_kitsa_admin_can_update_any_profile():
    """Kitsa admin can update any user's profile info."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    user    = make_user(id=5, profile_id="target-slug")
    profile = make_user_profile(user_id=5)
    db      = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),    # SELECT User WHERE profile_id = ...
        make_scalar_result(profile), # SELECT UserProfile WHERE user_id = ...
        MagicMock(),                 # UPDATE UserProfile SET company_name (result unused)
    ])

    with patch("profiles.user.info.handler_profile_user_update_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=True)):
        result = await handler(
            UpdateUserInfoForm(user_id=777, profile_id="target-slug", company_name="Kitsa HQ"),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_unknown_profile_id_returns_error():
    """Unknown profile_id returns a soft error, not an exception."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))

    result = await handler(
        UpdateUserInfoForm(user_id=1, profile_id="nobody", name="Whoever"),
        db
    )

    assert result.status.value == "error"
    assert "not found" in result.message.lower()


@pytest.mark.asyncio
async def test_no_fields_provided_returns_success_without_commit():
    """Calling the handler with no updatable fields returns success without touching DB."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    user = make_user(id=5, profile_id="my-slug")
    db   = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(user))

    with patch("profiles.user.info.handler_profile_user_update_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserInfoForm(user_id=5, profile_id="my-slug"),   # all optional fields omitted
            db
        )

    assert result.status.value == "success"
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_creates_profile_row_when_missing():
    """If UserProfile doesn't exist yet, the handler creates a new row (db.add)."""
    from profiles.user.info.handler_profile_user_update_info import handler, UpdateUserInfoForm

    user = make_user(id=5, profile_id="new-user")
    db   = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),     # User found
        make_scalar_result(None),     # No existing UserProfile
    ])

    with patch("profiles.user.info.handler_profile_user_update_info.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserInfoForm(user_id=5, profile_id="new-user", company_name="Acme Inc"),
            db
        )

    assert result.status.value == "success"
    db.add.assert_called_once()    # new UserProfile created
    db.commit.assert_awaited_once()
