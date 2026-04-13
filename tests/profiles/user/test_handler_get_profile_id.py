"""
Unit tests for handler_profile_user_get_profile_id

Mirrors handler_profile_org_get_profile_id — returns profile_id + user_uq_id
from a numeric user_id. This endpoint is public (OptionalUserContext).
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from tests.conftest import make_mock_db


def _make_row(id=1, profile_id="john-doe", user_uq_id="ku-abc12345"):
    row = MagicMock()
    row.id = id
    row.profile_id = profile_id
    row.user_uq_id = user_uq_id
    return row


@pytest.mark.asyncio
async def test_returns_profile_id_and_uq_id():
    """Successful lookup by user_id returns profile_id and user_uq_id."""
    from profiles.user.info.handler_profile_user_get_profile_id import handler, UserProfileIdRequest

    row = _make_row(id=42, profile_id="jane-doe", user_uq_id="ku-jane0001")
    db  = make_mock_db()
    mock_result = MagicMock()
    mock_result.first.return_value = row
    db.execute = AsyncMock(return_value=mock_result)

    result = await handler(UserProfileIdRequest(user_id=42), db)

    assert result.status.value == "success"
    assert result.data["profile_id"] == "jane-doe"
    assert result.data["user_uq_id"] == "ku-jane0001"
    assert result.data["user_id"] == 42


@pytest.mark.asyncio
async def test_raises_404_for_unknown_user():
    """Non-existent user_id raises HTTPException 404."""
    from profiles.user.info.handler_profile_user_get_profile_id import handler, UserProfileIdRequest

    db = make_mock_db()
    mock_result = MagicMock()
    mock_result.first.return_value = None
    db.execute = AsyncMock(return_value=mock_result)

    with pytest.raises(HTTPException) as exc_info:
        await handler(UserProfileIdRequest(user_id=9999), db)

    assert exc_info.value.status_code == 404
