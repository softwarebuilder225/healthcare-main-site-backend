"""
Unit tests for handler_qr_redirect

The QR redirect handler supports three profile types:
  - "org"  → looks up Organization.org_uq_id → redirects to /o/{profile_id}
  - "site" → looks up KitsaSite.kitsa_id     → redirects to /s/{profile_id}
  - "user" → looks up User.user_uq_id        → redirects to /u/{profile_id}

The "user" branch was added as part of the org-parity refactoring.

Key behaviours under test
--------------------------
1. user type with valid user_uq_id → 301 redirect to /u/{profile_id}
2. user type with unknown user_uq_id → HTTP 404
3. org type works correctly (regression)
4. site type works correctly (regression)
5. invalid profile_type → HTTP 400
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from tests.conftest import make_mock_db, make_scalar_result


def make_org(org_uq_id="ko-abc12345", profile_id="test-org"):
    org = MagicMock()
    org.org_uq_id = org_uq_id
    org.profile_id = profile_id
    return org


def make_site(kitsa_id="ks-site01", profile_id="test-site"):
    site = MagicMock()
    site.kitsa_id = kitsa_id
    site.profile_id = profile_id
    return site


def make_user(user_uq_id="ku-abc12345", profile_id="john-doe"):
    user = MagicMock()
    user.user_uq_id = user_uq_id
    user.profile_id = profile_id
    return user


# ---------------------------------------------------------------------------
# User QR redirect (new branch added in org-parity refactoring)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_user_qr_redirect_returns_301_to_profile():
    """Valid user_uq_id → 301 permanent redirect to /u/{profile_id}."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    user = make_user(user_uq_id="ku-abc12345", profile_id="john-doe")
    db   = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(user))

    with patch("profiles.common.qr_code.handler_qr_redirect.settings") as mock_settings:
        mock_settings.FRONTEND_URL = "https://dev.kitsa.com"
        result = await handler(
            QRRedirectRequest(profile_type="user", unique_id="ku-abc12345"), db
        )

    assert isinstance(result, RedirectResponse)
    assert result.status_code == 301
    assert "/u/john-doe" in result.headers["location"]


@pytest.mark.asyncio
async def test_user_qr_redirect_404_when_user_not_found():
    """Unknown user_uq_id raises HTTP 404."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))

    with pytest.raises(HTTPException) as exc_info:
        await handler(
            QRRedirectRequest(profile_type="user", unique_id="ku-doesnotexist"), db
        )

    assert exc_info.value.status_code == 404
    assert "not found" in exc_info.value.detail.lower()


# ---------------------------------------------------------------------------
# Org QR redirect (regression)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_org_qr_redirect_returns_301_to_profile():
    """Valid org_uq_id → 301 redirect to /o/{profile_id}."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    org = make_org(org_uq_id="ko-abc12345", profile_id="my-org")
    db  = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(org))

    with patch("profiles.common.qr_code.handler_qr_redirect.settings") as mock_settings:
        mock_settings.FRONTEND_URL = "https://dev.kitsa.com"
        result = await handler(
            QRRedirectRequest(profile_type="org", unique_id="ko-abc12345"), db
        )

    assert result.status_code == 301
    assert "/o/my-org" in result.headers["location"]


@pytest.mark.asyncio
async def test_org_qr_redirect_404_when_org_not_found():
    """Unknown org_uq_id raises HTTP 404."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    db = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(None))

    with pytest.raises(HTTPException) as exc_info:
        await handler(
            QRRedirectRequest(profile_type="org", unique_id="ko-doesnotexist"), db
        )

    assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Site QR redirect (regression)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_site_qr_redirect_returns_301_to_profile():
    """Valid kitsa_id → 301 redirect to /s/{profile_id}."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    site = make_site(kitsa_id="ks-site01", profile_id="my-site")
    db   = make_mock_db()
    db.execute = AsyncMock(return_value=make_scalar_result(site))

    with patch("profiles.common.qr_code.handler_qr_redirect.settings") as mock_settings:
        mock_settings.FRONTEND_URL = "https://dev.kitsa.com"
        result = await handler(
            QRRedirectRequest(profile_type="site", unique_id="ks-site01"), db
        )

    assert result.status_code == 301
    assert "/s/my-site" in result.headers["location"]


# ---------------------------------------------------------------------------
# Invalid profile type
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_invalid_profile_type_raises_400():
    """Passing an unknown profile_type (e.g. 'team') raises HTTP 400."""
    from profiles.common.qr_code.handler_qr_redirect import handler, QRRedirectRequest

    db = make_mock_db()

    with pytest.raises(HTTPException) as exc_info:
        await handler(
            QRRedirectRequest(profile_type="team", unique_id="some-id"), db
        )

    assert exc_info.value.status_code == 400
    assert "invalid profile type" in exc_info.value.detail.lower()
