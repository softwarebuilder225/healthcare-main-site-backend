"""
Shared pytest fixtures for the kitsa-main-site-backend test suite.

Path layout:
  - src-backend-app/  → app code (routers, handlers)
  - _common/          → shared library (models, db, cache, auth)

Both directories are injected into sys.path here so all imports resolve the
same way they do at runtime.
"""
import sys
import os
import json
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Python path bootstrap
# ---------------------------------------------------------------------------
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR   = os.path.join(REPO_ROOT, "src-backend-app")
COMMON_DIR = os.path.join(REPO_ROOT, "_common")

for p in (APP_DIR, COMMON_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

# ---------------------------------------------------------------------------
# Minimal environment so config_settings doesn't blow up before any test
# ---------------------------------------------------------------------------
os.environ.setdefault("STAGE", "dev")
os.environ.setdefault("RUN_LOCAL", "true")
os.environ.setdefault("FRONTEND_URL", "https://dev.kitsa.com")


# ---------------------------------------------------------------------------
# DB mock helpers
# ---------------------------------------------------------------------------

def make_scalar_result(value):
    """Wrap a single ORM object in a mock that looks like an AsyncResult."""
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = value
    mock_result.first.return_value = value  # for non-scalar queries
    return mock_result


def make_all_result(values):
    """Wrap a list in a mock that looks like an AsyncResult using .all()."""
    mock_result = MagicMock()
    mock_result.all.return_value = values
    return mock_result


def make_mock_db():
    """Return a fresh AsyncMock database session."""
    db = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.add = MagicMock()       # add() is synchronous in SQLAlchemy
    return db


# ---------------------------------------------------------------------------
# Redis mock helpers
# ---------------------------------------------------------------------------

class FakeRedis:
    """In-memory Redis substitute for cache tests.

    Supports enough of the aioredis / redis-py async API to exercise the
    @with_cache and @with_cache_invalidation decorators.
    """

    def __init__(self):
        self._store: dict[str, bytes] = {}
        self._calls: list[str] = []          # log of operations for assertions

    async def get(self, key: str):
        self._calls.append(f"get:{key}")
        return self._store.get(key)

    async def setex(self, key: str, ttl: int, value):
        self._calls.append(f"setex:{key}")
        if isinstance(value, str):
            value = value.encode()
        self._store[key] = value

    async def delete(self, key: str):
        self._calls.append(f"delete:{key}")
        return self._store.pop(key, None) is not None

    async def scan_iter(self, match: str = "*"):
        """Yield keys matching a simple glob (only * is supported)."""
        import fnmatch
        for k in list(self._store.keys()):
            key_str = k.decode() if isinstance(k, bytes) else k
            if fnmatch.fnmatch(key_str, match):
                yield key_str

    def seed(self, key: str, data: dict):
        """Pre-populate a cache entry (simulates a prior warm cache)."""
        self._store[key] = json.dumps(data).encode()

    def has_key(self, key: str) -> bool:
        return key in self._store

    def get_calls(self) -> list[str]:
        return self._calls.copy()


@pytest.fixture
def fake_redis():
    return FakeRedis()


# ---------------------------------------------------------------------------
# Common SQLAlchemy model stubs
# ---------------------------------------------------------------------------

def make_user(
    id=1,
    user_uq_id="ku-abc12345",
    profile_id="john-doe",
    name="John Doe",
    email="john@example.com",
    profile_photo_original_url=None,
    profile_photo_thumbnail_url=None,
    profile_photo_medium_url=None,
    qr_code_url=None,
):
    user = MagicMock()
    user.id = id
    user.user_uq_id = user_uq_id
    user.profile_id = profile_id
    user.name = name
    user.email = email
    user.profile_photo_original_url = profile_photo_original_url
    user.profile_photo_thumbnail_url = profile_photo_thumbnail_url
    user.profile_photo_medium_url = profile_photo_medium_url
    user.qr_code_url = qr_code_url
    return user


def make_user_profile(user_id=1, is_profile_visible=True, date_of_birth=None, company_name=None):
    profile = MagicMock()
    profile.user_id = user_id
    profile.is_profile_visible = is_profile_visible
    profile.date_of_birth = date_of_birth
    profile.company_name = company_name
    return profile


def make_user_contact(
    user_id=1,
    phone_primary=None,
    address_line1=None,
    address_line2=None,
    city=None,
    state=None,
    postal_code=None,
    country=None,
):
    contact = MagicMock()
    contact.user_id = user_id
    contact.phone_primary = phone_primary
    contact.address_line1 = address_line1
    contact.address_line2 = address_line2
    contact.city = city
    contact.state = state
    contact.postal_code = postal_code
    contact.country = country
    return contact
