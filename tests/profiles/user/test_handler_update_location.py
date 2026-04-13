"""
Unit tests for handler_profile_user_update_location

IMPORTANT — Database layout
-----------------------------
There is NO separate user_address table. Addresses (and phone) are stored in
the `users.user_contact` table, backed by the UserContact SQLAlchemy model
from _common/common/sqlalchemy_models/user/profile.py.

The handler upserts into UserContact:
  • UPDATE if a row for user_id exists
  • INSERT (db.add) if no row exists yet
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from tests.conftest import make_mock_db, make_scalar_result, make_user, make_user_contact


@pytest.mark.asyncio
async def test_owner_can_update_location():
    """Owner updating their own address into users.user_contact succeeds."""
    from profiles.user.info.handler_profile_user_update_location import handler, UpdateUserLocationForm

    user    = make_user(id=7, profile_id="traveler")
    contact = make_user_contact(user_id=7, city="Old City")
    db      = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),    # resolve User by profile_id
        make_scalar_result(contact), # look up existing UserContact
        MagicMock(),                 # UPDATE UserContact (result unused)
    ])

    with patch("profiles.user.info.handler_profile_user_update_location.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserLocationForm(
                user_id=7, profile_id="traveler",
                city="New York", state="NY", country="USA"
            ),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_creates_contact_row_when_missing():
    """
    When no UserContact exists yet the handler creates a new row via db.add.
    This verifies addresses are upserted into users.user_contact, not a
    user_address table.
    """
    from profiles.user.info.handler_profile_user_update_location import handler, UpdateUserLocationForm

    user = make_user(id=8, profile_id="newcomer")
    db   = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),  # User found
        make_scalar_result(None),  # No existing UserContact
    ])

    with patch("profiles.user.info.handler_profile_user_update_location.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserLocationForm(
                user_id=8, profile_id="newcomer",
                address_line1="123 Main St", city="Austin", state="TX",
                postal_code="78701", country="USA"
            ),
            db
        )

    assert result.status.value == "success"
    db.add.assert_called_once()       # new UserContact row created
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_owner_non_admin_is_rejected():
    """Another user who is not an admin cannot update someone else's location."""
    from profiles.user.info.handler_profile_user_update_location import handler, UpdateUserLocationForm

    user = make_user(id=10, profile_id="target")
    db   = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(user))

    with patch("profiles.user.info.handler_profile_user_update_location.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=False)):
        result = await handler(
            UpdateUserLocationForm(user_id=99, profile_id="target", city="Spy City"),
            db
        )

    assert result.status.value == "error"
    assert "permission" in result.message.lower()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_country_code_raises_validation_error():
    """Country must be a 3-letter ISO code; passing 'US' (2 letters) → ValidationError."""
    from profiles.user.info.handler_profile_user_update_location import UpdateUserLocationForm
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UpdateUserLocationForm(
            user_id=1, profile_id="slug",
            country="US"   # should be "USA"
        )


@pytest.mark.asyncio
async def test_kitsa_admin_can_update_any_location():
    """Kitsa admin bypasses the ownership check."""
    from profiles.user.info.handler_profile_user_update_location import handler, UpdateUserLocationForm

    user    = make_user(id=10, profile_id="target")
    contact = make_user_contact(user_id=10)
    db      = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),
        make_scalar_result(contact),
        MagicMock(),                 # UPDATE UserContact (result unused)
    ])

    with patch("profiles.user.info.handler_profile_user_update_location.check_kitsa_admin_superadmin",
               new=AsyncMock(return_value=True)):
        result = await handler(
            UpdateUserLocationForm(user_id=777, profile_id="target", city="Admin City", country="CAN"),
            db
        )

    assert result.status.value == "success"
    db.commit.assert_awaited_once()
