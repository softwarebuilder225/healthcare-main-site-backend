"""
Cache behaviour tests for the user profile routes.

These tests verify the @with_cache and @with_cache_invalidation decorators
work correctly for the user profile endpoints. They operate at the decorator
level — wrapping lightweight mock handlers — which keeps the tests fast and
free of database/auth dependencies.

How the decorators work (summary)
----------------------------------
@with_cache(key, invalidation_keys, ttl)
  1. Calls `await get_redis_client()` on every request.
  2. Key format: ``{key}:{inv_key=val}:hash={12-char-md5-of-extra-params}``
  3. On cache HIT  → returns the cached dict directly (no handler call).
  4. On cache MISS → calls handler, then schedules ``asyncio.create_task`` to
     write the response to Redis (non-blocking background task).
  5. Only caches responses with ``ResponseStatus.SUCCESS``.

@with_cache_invalidation(keys, invalidation_keys)
  1. Runs the handler first.
  2. After the handler returns, synchronously scans Redis for matching keys
     using ``scan_iter(match="{key}:{inv_str}:*")`` and deletes all of them.

Test strategy
-------------
- FakeRedis (from conftest) is injected via
  ``patch("common.cache.redis_config.get_redis_client", new=AsyncMock(return_value=fake_redis))``.
- For @with_cache: ``await asyncio.sleep(0)`` is used after each call to drain
  the event loop so the background cache-write task completes before asserting.
- For @with_cache_invalidation: no sleep needed — invalidation is synchronous.
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from common.models.api_models import StandardResponse, ResponseStatus
from common.cache.route_cache import with_cache, with_cache_invalidation, _generate_cache_key

from tests.conftest import FakeRedis, make_mock_db, make_scalar_result, make_all_result, make_user, make_user_profile, make_user_contact


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _patched_redis(fake_redis: FakeRedis):
    """Context manager: patches get_redis_client to return *fake_redis*."""
    return patch(
        "common.cache.route_cache.get_redis_client",
        new=AsyncMock(return_value=fake_redis)
    )


def _make_success_response(**data):
    return StandardResponse(status=ResponseStatus.SUCCESS, message="ok", data=data)


def _make_error_response(message="not found"):
    return StandardResponse(status=ResponseStatus.ERROR, message=message, data=None)


# ---------------------------------------------------------------------------
# @with_cache — basic cache miss / hit cycle
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cache_miss_calls_handler_and_schedules_redis_write():
    """
    First request to a cold cache:
    - handler IS called
    - Redis setex is scheduled (background task)
    """
    fake_redis = FakeRedis()
    call_count = 0

    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def route_fn(profile_id: str, db, user_context):
        nonlocal call_count
        call_count += 1
        return _make_success_response(profile_id=profile_id)

    with _patched_redis(fake_redis):
        await route_fn(profile_id="john-doe", db=None, user_context=None)
        await asyncio.sleep(0)  # flush background task (asyncio.create_task)

    assert call_count == 1, "handler should have been called on cache miss"
    assert any("setex:" in c for c in fake_redis.get_calls()), \
        "Redis.setex should have been called to store the result"


@pytest.mark.asyncio
async def test_cache_hit_skips_handler_entirely():
    """
    Second request with a warm cache:
    - handler is NOT called
    - Redis.get is called and the cached dict is returned directly
    """
    fake_redis = FakeRedis()
    expected_data = {"profile_id": "john-doe", "name": "John Doe"}

    # Pre-seed the cache with the exact key the decorator will generate
    cache_key = _generate_cache_key(
        "profile/user/info", ["profile_id"],
        profile_id="john-doe", db=None, user_context=None
    )
    fake_redis.seed(cache_key, {"status": "success", "message": "ok", "data": expected_data})

    handler_called = False

    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def route_fn(profile_id: str, db, user_context):
        nonlocal handler_called
        handler_called = True
        return _make_success_response(profile_id=profile_id)

    with _patched_redis(fake_redis):
        result = await route_fn(profile_id="john-doe", db=None, user_context=None)

    assert not handler_called, "handler must NOT be called on cache hit"
    assert result["data"]["profile_id"] == "john-doe"
    assert any("get:" in c for c in fake_redis.get_calls())


@pytest.mark.asyncio
async def test_error_response_is_not_cached():
    """
    Error responses (ResponseStatus.ERROR) must never be written to Redis.
    Re-running the route a second time should still call the handler.
    """
    fake_redis = FakeRedis()
    call_count = 0

    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def route_fn(profile_id: str, db, user_context):
        nonlocal call_count
        call_count += 1
        return _make_error_response("User not found")

    with _patched_redis(fake_redis):
        await route_fn(profile_id="ghost-user", db=None, user_context=None)
        await asyncio.sleep(0)
        # call again — if incorrectly cached, handler would be skipped
        await route_fn(profile_id="ghost-user", db=None, user_context=None)
        await asyncio.sleep(0)

    assert call_count == 2, "handler must be called twice; errors are not cached"
    assert not any("setex:" in c for c in fake_redis.get_calls()), \
        "Redis.setex must NOT be called for error responses"


@pytest.mark.asyncio
async def test_different_profile_ids_use_different_cache_keys():
    """Each profile_id gets its own cache slot; data does not bleed between profiles."""
    fake_redis = FakeRedis()

    key_alice = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="alice", db=None, user_context=None)
    key_bob   = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="bob",   db=None, user_context=None)

    fake_redis.seed(key_alice, {"status": "success", "message": "ok", "data": {"name": "Alice"}})
    fake_redis.seed(key_bob,   {"status": "success", "message": "ok", "data": {"name": "Bob"}})

    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def route_fn(profile_id: str, db, user_context):
        return _make_success_response(name="WRONG — should be from cache")

    with _patched_redis(fake_redis):
        res_alice = await route_fn(profile_id="alice", db=None, user_context=None)
        res_bob   = await route_fn(profile_id="bob",   db=None, user_context=None)

    assert res_alice["data"]["name"] == "Alice"
    assert res_bob["data"]["name"]   == "Bob"


@pytest.mark.asyncio
async def test_cache_gracefully_disabled_when_redis_unavailable():
    """
    If Redis is unreachable, caching is silently disabled and the handler still runs.
    The request must succeed (graceful degradation).
    """
    call_count = 0

    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def route_fn(profile_id: str, db, user_context):
        nonlocal call_count
        call_count += 1
        return _make_success_response(profile_id=profile_id)

    with patch("common.cache.route_cache.get_redis_client",
               new=AsyncMock(side_effect=ConnectionError("Redis down"))):
        result = await route_fn(profile_id="john-doe", db=None, user_context=None)

    assert call_count == 1
    assert result.status.value == "success"


# ---------------------------------------------------------------------------
# @with_cache_invalidation — mutation clears matching keys
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_invalidation_deletes_target_profile_cache_key():
    """
    After a PUT update, the cached entry for *that* profile_id is removed.
    Unrelated profile_id caches must be untouched.
    """
    fake_redis = FakeRedis()

    john_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                   profile_id="john-doe", db=None, user_context=None)
    jane_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                   profile_id="jane-doe", db=None, user_context=None)

    fake_redis.seed(john_key, {"status": "success"})
    fake_redis.seed(jane_key, {"status": "success"})

    @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
    async def mutation_fn(profile_id: str, db):
        return _make_success_response()

    with _patched_redis(fake_redis):
        await mutation_fn(profile_id="john-doe", db=None)

    assert not fake_redis.has_key(john_key), "john-doe's cache must be deleted"
    assert fake_redis.has_key(jane_key),     "jane-doe's cache must be untouched"


@pytest.mark.asyncio
async def test_invalidation_removes_all_hash_variants_for_profile():
    """
    A profile may have multiple cached hashes (e.g., different query params).
    All variants matching the profile_id should be cleared by a single mutation.
    """
    fake_redis = FakeRedis()

    k1 = "profile/user/info:profile_id=multi-user:hash=aaa111bbb222"
    k2 = "profile/user/info:profile_id=multi-user:hash=ccc333ddd444"
    other = "profile/user/info:profile_id=other-user:hash=zzz999xxx888"

    for k in (k1, k2, other):
        fake_redis.seed(k, {"status": "success"})

    @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
    async def mutation_fn(profile_id: str, db):
        return _make_success_response()

    with _patched_redis(fake_redis):
        await mutation_fn(profile_id="multi-user", db=None)

    assert not fake_redis.has_key(k1),    "first hash variant must be deleted"
    assert not fake_redis.has_key(k2),    "second hash variant must be deleted"
    assert fake_redis.has_key(other),      "other user's cache must be untouched"


@pytest.mark.asyncio
async def test_invalidation_clears_multiple_cache_key_types():
    """
    update_user_location uses @with_cache_invalidation with TWO keys:
    ["profile/user/info", "profile/user/location"].
    Both should be cleared on mutation.
    """
    fake_redis = FakeRedis()

    info_key     = "profile/user/info:profile_id=user-x:hash=abc123456789"
    location_key = "profile/user/location:profile_id=user-x:hash=def987654321"

    fake_redis.seed(info_key,     {"status": "success"})
    fake_redis.seed(location_key, {"status": "success"})

    @with_cache_invalidation(
        keys=["profile/user/info", "profile/user/location"],
        invalidation_keys=["profile_id"]
    )
    async def update_location_fn(profile_id: str, db):
        return _make_success_response()

    with _patched_redis(fake_redis):
        await update_location_fn(profile_id="user-x", db=None)

    assert not fake_redis.has_key(info_key),     "info cache must be cleared"
    assert not fake_redis.has_key(location_key), "location cache must be cleared"


@pytest.mark.asyncio
async def test_invalidation_still_runs_when_no_cached_keys_exist():
    """
    Invalidation on an already-cold cache (no keys to delete) must not raise.
    The handler result should still be returned normally.
    """
    fake_redis = FakeRedis()

    @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
    async def mutation_fn(profile_id: str, db):
        return _make_success_response(profile_id=profile_id)

    with _patched_redis(fake_redis):
        result = await mutation_fn(profile_id="no-cache-yet", db=None)

    assert result.status.value == "success"


# ---------------------------------------------------------------------------
# End-to-end: real handler + cache decorator
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_info_handler_result_is_cached_on_miss():
    """
    The actual handler_profile_user_get_info + @with_cache integration:
    - First call (miss): DB is queried, result cached in FakeRedis.
    - Second call (hit): DB is NOT queried, stale FakeRedis data returned.
    """
    from profiles.user.info.handler_profile_user_get_info import handler as get_info_handler

    user    = make_user(id=1, profile_id="cached-user", qr_code_url="qr.png")
    profile = make_user_profile(user_id=1, is_profile_visible=True)
    contact = make_user_contact(user_id=1, city="Austin")

    fake_redis = FakeRedis()

    # Wrap the handler the same way the route does
    @with_cache(key="profile/user/info", invalidation_keys=["profile_id"])
    async def cached_get_info(profile_id: str, db, user_context):
        from profiles.user.info.handler_profile_user_get_info import UserDetailRequest
        req = UserDetailRequest(profile_id=profile_id)
        req.user_id = user_context["user_id"] if user_context else None
        return await get_info_handler(req, db)

    db = make_mock_db()
    db.execute = AsyncMock(side_effect=[
        make_scalar_result(user),
        make_scalar_result(profile),
        make_scalar_result(contact),
        make_all_result([]),           # org memberships query
    ])

    with _patched_redis(fake_redis), \
         patch("common.utils.config_settings.get_settings") as mock_settings:
        mock_settings.return_value.s3_key_to_datastore_url = lambda x: x
        # First call — cache miss
        result1 = await cached_get_info(profile_id="cached-user", db=db, user_context=None)
        await asyncio.sleep(0)  # let background write task complete

    # FakeRedis should now hold the cached response
    cache_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="cached-user", db=None, user_context=None)
    assert fake_redis.has_key(cache_key), "result should have been written to Redis"
    assert result1.status.value == "success"

    # Second call — cache hit, db should NOT be queried
    db2 = make_mock_db()
    db2.execute = AsyncMock()  # if called, test fails

    with _patched_redis(fake_redis):
        result2 = await cached_get_info(profile_id="cached-user", db=db2, user_context=None)

    db2.execute.assert_not_awaited()
    assert result2["data"]["profile_id"] == "cached-user"


@pytest.mark.asyncio
async def test_update_info_invalidates_get_info_cache():
    """
    After a PUT /{profile_id}/info the cached GET /{profile_id}/detail/info key is deleted.
    This mirrors the @with_cache_invalidation(keys=["profile/user/info"]) on the route.
    """
    fake_redis = FakeRedis()

    cache_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="update-me", db=None, user_context=None)
    fake_redis.seed(cache_key, {"status": "success", "message": "ok", "data": {}})

    assert fake_redis.has_key(cache_key), "precondition: cache is warm"

    @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
    async def update_info_fn(profile_id: str, db, user_context):
        return _make_success_response(profile_id=profile_id)

    with _patched_redis(fake_redis):
        await update_info_fn(profile_id="update-me", db=None, user_context=None)

    assert not fake_redis.has_key(cache_key), \
        "PUT info must invalidate the corresponding GET info cache entry"
