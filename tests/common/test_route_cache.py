"""
Tests for cache helper fixes in common.cache.route_cache.

Covers three fixes made during the 2026-04 cache audit:

  Fix 1 — invalidate_cache_for_entities: mixed list/scalar params must produce
           complete invalidation patterns (cartesian product), not drop scalar
           params when a list param is present.

  Fix 2 — with_cache_invalidation: must NOT evict cache entries when the
           mutation handler returns an error response.

  Fix 3 — Broad site_list/table scan was replaced with entity-scoped
           invalidation; verify that invalidate_cache_for_entities only touches
           keys for the supplied org_id and leaves other orgs' keys intact.

Test strategy
-------------
- FakeRedis from conftest is used for all Redis interactions.
- Decorators are tested by wrapping lightweight inline async functions, keeping
  tests fast and free of database / auth dependencies.
- asyncio.sleep(0) is used where with_cache schedules a background write task.
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from common.models.api_models import StandardResponse, ResponseStatus
from common.cache.route_cache import (
    with_cache,
    with_cache_invalidation,
    invalidate_cache_for_entities,
    _generate_cache_key,
)

from tests.conftest import FakeRedis


# ---------------------------------------------------------------------------
# Helpers shared across tests
# ---------------------------------------------------------------------------

def _patched_redis(fake_redis: FakeRedis):
    return patch(
        "common.cache.route_cache.get_redis_client",
        new=AsyncMock(return_value=fake_redis),
    )


def _ok(**data):
    return StandardResponse(status=ResponseStatus.SUCCESS, message="ok", data=data or {})


def _err(msg="something went wrong"):
    return StandardResponse(status=ResponseStatus.ERROR, message=msg, data=None)


# ---------------------------------------------------------------------------
# Fix 1 — invalidate_cache_for_entities: cartesian product correctness
# ---------------------------------------------------------------------------

class TestInvalidateCacheForEntities:
    """
    Directly tests invalidate_cache_for_entities() with pre-seeded FakeRedis keys
    to confirm which patterns are deleted and which survive.
    """

    @pytest.mark.asyncio
    async def test_all_scalar_params_produce_one_pattern(self):
        """Single-value params: one combined invalidation pattern, nothing else removed."""
        fake_redis = FakeRedis()
        target = "profile/info:profile_id=abc:org_id=7:hash=aaaaaaaaaaaa"
        bystander = "profile/info:profile_id=xyz:org_id=7:hash=bbbbbbbbbbbb"
        fake_redis.seed(target, {"status": "success"})
        fake_redis.seed(bystander, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["profile/info"],
                invalidation_params={"profile_id": "abc", "org_id": "7"},
            )

        assert not fake_redis.has_key(target), "target key must be deleted"
        assert fake_redis.has_key(bystander), "bystander with different profile_id must survive"

    @pytest.mark.asyncio
    async def test_single_list_param_without_scalars_fans_out(self):
        """List with no scalar companions: one pattern per list value."""
        fake_redis = FakeRedis()
        key_a = "site_list/table:org_id=1:hash=aaa"
        key_b = "site_list/table:org_id=2:hash=bbb"
        key_c = "site_list/table:org_id=3:hash=ccc"
        for k in (key_a, key_b, key_c):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": [1, 2]},
            )

        assert not fake_redis.has_key(key_a), "org_id=1 key must be deleted"
        assert not fake_redis.has_key(key_b), "org_id=2 key must be deleted"
        assert fake_redis.has_key(key_c), "org_id=3 must survive (not in list)"

    @pytest.mark.asyncio
    async def test_list_param_with_scalar_preserves_scalar_in_every_pattern(self):
        """
        BUG FIX — before the fix, scalar params were dropped when a list param
        was present, producing broad patterns like `profile_id=a:*` instead of
        `profile_id=a:org_id=7:*`.  The fix generates full combinations.
        """
        fake_redis = FakeRedis()

        # Both of these share org_id=7 — only these should be deleted
        target_a = "profile/org/sites:profile_id=alice:org_id=7:hash=aaaa"
        target_b = "profile/org/sites:profile_id=bob:org_id=7:hash=bbbb"
        # Same profile_ids but different org — must NOT be deleted
        survivor_a = "profile/org/sites:profile_id=alice:org_id=99:hash=cccc"
        survivor_b = "profile/org/sites:profile_id=bob:org_id=99:hash=dddd"

        for k in (target_a, target_b, survivor_a, survivor_b):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["profile/org/sites"],
                invalidation_params={"profile_id": ["alice", "bob"], "org_id": "7"},
            )

        assert not fake_redis.has_key(target_a), "alice/org=7 must be deleted"
        assert not fake_redis.has_key(target_b), "bob/org=7 must be deleted"
        assert fake_redis.has_key(survivor_a), "alice/org=99 must NOT be deleted"
        assert fake_redis.has_key(survivor_b), "bob/org=99 must NOT be deleted"

    @pytest.mark.asyncio
    async def test_list_param_with_two_scalars_preserves_both_scalars(self):
        """All scalar companions are included in every generated pattern."""
        fake_redis = FakeRedis()

        target = "cache/family:entity_id=X:region=us:tenant=kitsa:hash=aaaa"
        wrong_region = "cache/family:entity_id=X:region=eu:tenant=kitsa:hash=bbbb"
        wrong_tenant = "cache/family:entity_id=X:region=us:tenant=other:hash=cccc"
        fake_redis.seed(target, {"status": "success"})
        fake_redis.seed(wrong_region, {"status": "success"})
        fake_redis.seed(wrong_tenant, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["cache/family"],
                invalidation_params={"entity_id": ["X"], "region": "us", "tenant": "kitsa"},
            )

        assert not fake_redis.has_key(target), "exact match must be deleted"
        assert fake_redis.has_key(wrong_region), "different region must survive"
        assert fake_redis.has_key(wrong_tenant), "different tenant must survive"

    @pytest.mark.asyncio
    async def test_single_element_list_behaves_like_scalar(self):
        """A list with one value should behave identically to passing that value directly."""
        fake_redis = FakeRedis()
        key = "cache/family:org_id=42:hash=xxxx"
        fake_redis.seed(key, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["cache/family"],
                invalidation_params={"org_id": [42]},
            )

        assert not fake_redis.has_key(key)

    @pytest.mark.asyncio
    async def test_multiple_cache_key_families_all_cleared(self):
        """When keys contains multiple families, each is cleared for every entity."""
        fake_redis = FakeRedis()
        info_key  = "profile/info:profile_id=p1:hash=aaaa"
        photo_key = "profile/photos:profile_id=p1:hash=bbbb"
        other_key = "profile/info:profile_id=p2:hash=cccc"

        for k in (info_key, photo_key, other_key):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["profile/info", "profile/photos"],
                invalidation_params={"profile_id": "p1"},
            )

        assert not fake_redis.has_key(info_key)
        assert not fake_redis.has_key(photo_key)
        assert fake_redis.has_key(other_key), "p2 cache must survive"

    @pytest.mark.asyncio
    async def test_no_keys_in_redis_does_not_raise(self):
        """Cold cache (nothing to delete) must succeed without error."""
        fake_redis = FakeRedis()
        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["profile/info"],
                invalidation_params={"profile_id": "nobody"},
            )
        # No assertion needed beyond "did not raise"

    @pytest.mark.asyncio
    async def test_redis_client_resolved_when_not_provided(self):
        """When redis=None, the helper must resolve its own client and still work."""
        fake_redis = FakeRedis()
        key = "profile/info:profile_id=auto:hash=xxxx"
        fake_redis.seed(key, {"status": "success"})

        with _patched_redis(fake_redis):
            # No redis= argument — helper calls get_redis_client() internally
            await invalidate_cache_for_entities(
                keys=["profile/info"],
                invalidation_params={"profile_id": "auto"},
            )

        assert not fake_redis.has_key(key)

    @pytest.mark.asyncio
    async def test_redis_unavailable_does_not_raise(self):
        """If Redis is unreachable, the helper swallows the error gracefully."""
        with patch(
            "common.cache.route_cache.get_redis_client",
            new=AsyncMock(side_effect=ConnectionError("Redis down")),
        ):
            # Must not raise
            await invalidate_cache_for_entities(
                keys=["profile/info"],
                invalidation_params={"profile_id": "someone"},
            )

    @pytest.mark.asyncio
    async def test_multiple_list_params_generate_full_cartesian_product(self):
        """
        When two params are both lists, every combination must be invalidated
        (the full cross-product), not each list handled independently.

        Old (broken): {"a": [1,2], "b": ["x","y"]} → patterns a=1:*, a=2:*, b=x:*, b=y:*
        New (fixed):  {"a": [1,2], "b": ["x","y"]} → a=1:b=x:*, a=1:b=y:*, a=2:b=x:*, a=2:b=y:*
        """
        fake_redis = FakeRedis()
        # Seed all 4 combinations
        k_1x = "cache/family:a=1:b=x:hash=aaa"
        k_1y = "cache/family:a=1:b=y:hash=bbb"
        k_2x = "cache/family:a=2:b=x:hash=ccc"
        k_2y = "cache/family:a=2:b=y:hash=ddd"
        # Seed a key that must survive — different value on both axes
        k_3z = "cache/family:a=3:b=z:hash=eee"
        for k in (k_1x, k_1y, k_2x, k_2y, k_3z):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["cache/family"],
                invalidation_params={"a": [1, 2], "b": ["x", "y"]},
            )

        assert not fake_redis.has_key(k_1x), "a=1,b=x must be deleted"
        assert not fake_redis.has_key(k_1y), "a=1,b=y must be deleted"
        assert not fake_redis.has_key(k_2x), "a=2,b=x must be deleted"
        assert not fake_redis.has_key(k_2y), "a=2,b=y must be deleted"
        assert fake_redis.has_key(k_3z),     "a=3,b=z must survive"

    @pytest.mark.asyncio
    async def test_insertion_order_matches_cache_key_order(self):
        """
        The generated invalidation pattern preserves invalidation_params insertion
        order, which must match the invalidation_keys order used by @with_cache.
        Passing params in the wrong order produces a pattern that won't match any key.
        """
        fake_redis = FakeRedis()
        # Cache key written with invalidation_keys=["org_id", "profile_id"]
        # → key part order is org_id first, profile_id second
        correct_order_key = "cache/test:org_id=5:profile_id=abc:hash=xxxx"
        fake_redis.seed(correct_order_key, {"status": "success"})

        # Correct order — matches the key
        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["cache/test"],
                invalidation_params={"org_id": "5", "profile_id": "abc"},
            )
        assert not fake_redis.has_key(correct_order_key), "correct order must delete the key"

        # Wrong order — does NOT match (documents the caller contract)
        fake_redis.seed(correct_order_key, {"status": "success"})
        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["cache/test"],
                invalidation_params={"profile_id": "abc", "org_id": "5"},
            )
        # Pattern generated: cache/test:profile_id=abc:org_id=5:*
        # Stored key:       cache/test:org_id=5:profile_id=abc:hash=xxxx → NO MATCH
        assert fake_redis.has_key(correct_order_key), \
            "wrong insertion order produces non-matching pattern — documents the caller contract"


# ---------------------------------------------------------------------------
# Fix 2 — with_cache_invalidation: success-gate
# ---------------------------------------------------------------------------

class TestWithCacheInvalidationSuccessGate:
    """
    Verifies that with_cache_invalidation only evicts cache entries when the
    mutation handler returns a SUCCESS response.  An ERROR response must leave
    existing cache entries untouched.
    """

    @pytest.mark.asyncio
    async def test_success_response_invalidates_cache(self):
        """Sanity check: SUCCESS response still triggers invalidation."""
        fake_redis = FakeRedis()
        cache_key = _generate_cache_key(
            "profile/user/info", ["profile_id"],
            profile_id="user-a", db=None, user_context=None,
        )
        fake_redis.seed(cache_key, {"status": "success"})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def update_fn(profile_id: str, db, user_context):
            return _ok()

        with _patched_redis(fake_redis):
            result = await update_fn(profile_id="user-a", db=None, user_context=None)

        assert result.status.value == "success"
        assert not fake_redis.has_key(cache_key), "SUCCESS must invalidate the cache"

    @pytest.mark.asyncio
    async def test_error_response_does_not_invalidate_cache(self):
        """
        BUG FIX — before the fix, an ERROR response still evicted the cache.
        Now the decorator must return early without touching Redis.
        """
        fake_redis = FakeRedis()
        cache_key = _generate_cache_key(
            "profile/user/info", ["profile_id"],
            profile_id="user-b", db=None, user_context=None,
        )
        fake_redis.seed(cache_key, {"status": "success", "data": {"name": "Cached Bob"}})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def failing_update_fn(profile_id: str, db, user_context):
            return _err("Validation failed")

        with _patched_redis(fake_redis):
            result = await failing_update_fn(profile_id="user-b", db=None, user_context=None)

        assert result.status.value == "error"
        assert fake_redis.has_key(cache_key), \
            "ERROR response must NOT invalidate the cache — good data must be preserved"

    @pytest.mark.asyncio
    async def test_error_response_does_not_call_delete(self):
        """No Redis delete calls should be made when the handler returns ERROR."""
        fake_redis = FakeRedis()
        cache_key = "profile/user/info:profile_id=user-c:hash=aabbccddeeff"
        fake_redis.seed(cache_key, {"status": "success"})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def failing_fn(profile_id: str, db, user_context):
            return _err()

        with _patched_redis(fake_redis):
            await failing_fn(profile_id="user-c", db=None, user_context=None)

        delete_calls = [c for c in fake_redis.get_calls() if c.startswith("delete:")]
        assert len(delete_calls) == 0, f"No delete calls expected on ERROR, got: {delete_calls}"

    @pytest.mark.asyncio
    async def test_error_response_does_not_affect_sibling_cache_keys(self):
        """An ERROR response for one entity must leave ALL cache entries intact."""
        fake_redis = FakeRedis()
        key_c = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="user-c", db=None, user_context=None)
        key_d = _generate_cache_key("profile/user/info", ["profile_id"],
                                    profile_id="user-d", db=None, user_context=None)
        fake_redis.seed(key_c, {"status": "success"})
        fake_redis.seed(key_d, {"status": "success"})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def failing_fn(profile_id: str, db, user_context):
            return _err()

        with _patched_redis(fake_redis):
            await failing_fn(profile_id="user-c", db=None, user_context=None)

        assert fake_redis.has_key(key_c), "user-c cache must survive (error response)"
        assert fake_redis.has_key(key_d), "user-d cache must survive (unrelated)"

    @pytest.mark.asyncio
    async def test_handler_exception_does_not_invalidate_cache(self):
        """
        When the handler raises an exception (not just returns an error response),
        the exception propagates and no cache invalidation occurs.
        """
        fake_redis = FakeRedis()
        cache_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                        profile_id="user-e", db=None, user_context=None)
        fake_redis.seed(cache_key, {"status": "success"})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def raising_fn(profile_id: str, db, user_context):
            raise ValueError("DB exploded")

        with _patched_redis(fake_redis):
            with pytest.raises(ValueError):
                await raising_fn(profile_id="user-e", db=None, user_context=None)

        assert fake_redis.has_key(cache_key), "exception must leave cache intact"

    @pytest.mark.asyncio
    async def test_response_without_status_falls_through_to_invalidation(self):
        """
        A bare dict (no .status attribute) has status_value=None, which the gate
        treats as 'unknown — proceed'.  Invalidation runs.  The gate only blocks
        an explicit ResponseStatus.ERROR value; it does not block unknown types.

        In practice with_cache_invalidation should only decorate StandardResponse
        routes, so this scenario is a contract-violation from the caller.
        """
        fake_redis = FakeRedis()
        cache_key = _generate_cache_key("profile/user/info", ["profile_id"],
                                        profile_id="user-f", db=None, user_context=None)
        fake_redis.seed(cache_key, {"status": "success"})

        @with_cache_invalidation(keys=["profile/user/info"], invalidation_keys=["profile_id"])
        async def bare_dict_fn(profile_id: str, db, user_context):
            return {"ok": True}

        with _patched_redis(fake_redis):
            await bare_dict_fn(profile_id="user-f", db=None, user_context=None)

        # status_value is None → gate passes through → invalidation proceeds
        assert not fake_redis.has_key(cache_key), \
            "bare dict (no .status) passes the gate; invalidation still runs"

    @pytest.mark.asyncio
    async def test_multiple_keys_all_invalidated_on_success(self):
        """SUCCESS still clears all listed cache families."""
        fake_redis = FakeRedis()
        info_key = "profile/user/info:profile_id=user-g:hash=aaaa"
        own_key  = "profile/user/own_info:profile_id=user-g:hash=bbbb"
        fake_redis.seed(info_key, {"status": "success"})
        fake_redis.seed(own_key,  {"status": "success"})

        @with_cache_invalidation(
            keys=["profile/user/info", "profile/user/own_info"],
            invalidation_keys=["profile_id"],
        )
        async def update_fn(profile_id: str, db, user_context):
            return _ok()

        with _patched_redis(fake_redis):
            await update_fn(profile_id="user-g", db=None, user_context=None)

        assert not fake_redis.has_key(info_key), "info cache must be cleared on SUCCESS"
        assert not fake_redis.has_key(own_key),  "own_info cache must be cleared on SUCCESS"

    @pytest.mark.asyncio
    async def test_multiple_keys_all_preserved_on_error(self):
        """ERROR preserves every cache family."""
        fake_redis = FakeRedis()
        info_key = "profile/user/info:profile_id=user-h:hash=cccc"
        own_key  = "profile/user/own_info:profile_id=user-h:hash=dddd"
        fake_redis.seed(info_key, {"status": "success"})
        fake_redis.seed(own_key,  {"status": "success"})

        @with_cache_invalidation(
            keys=["profile/user/info", "profile/user/own_info"],
            invalidation_keys=["profile_id"],
        )
        async def failing_fn(profile_id: str, db, user_context):
            return _err()

        with _patched_redis(fake_redis):
            await failing_fn(profile_id="user-h", db=None, user_context=None)

        assert fake_redis.has_key(info_key), "info cache must be preserved on ERROR"
        assert fake_redis.has_key(own_key),  "own_info cache must be preserved on ERROR"


# ---------------------------------------------------------------------------
# Fix 3 — entity-scoped site_list/table invalidation
# Verifies that org-scoped invalidation only evicts that org's keys.
# (The broad scan_iter("site_list/table:*") was replaced with this pattern.)
# ---------------------------------------------------------------------------

class TestEntityScopedSiteListInvalidation:
    """
    Simulates the invalidation that now happens when toggling org site visibility.
    Confirms that only `site_list/table:org_id={org_id}:*` keys are deleted and
    that keys for other orgs (or unscoped global keys) survive.
    """

    @pytest.mark.asyncio
    async def test_org_scoped_invalidation_deletes_only_target_org(self):
        """Only the mutated org's cached site_list entries are evicted."""
        fake_redis = FakeRedis()

        org5_key1  = "site_list/table:org_id=5:hash=aaaa11111111"
        org5_key2  = "site_list/table:org_id=5:hash=bbbb22222222"
        org99_key  = "site_list/table:org_id=99:hash=cccc33333333"

        for k in (org5_key1, org5_key2, org99_key):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": 5},
            )

        assert not fake_redis.has_key(org5_key1), "org=5 hash variant 1 must be deleted"
        assert not fake_redis.has_key(org5_key2), "org=5 hash variant 2 must be deleted"
        assert fake_redis.has_key(org99_key),     "org=99 must survive"

    @pytest.mark.asyncio
    async def test_global_unscoped_keys_survive_org_invalidation(self):
        """
        Global site_list/table entries (no org_id prefix, just hash=...)
        are NOT touched by entity-scoped invalidation.  They expire on TTL.
        """
        fake_redis = FakeRedis()

        org5_key    = "site_list/table:org_id=5:hash=aaaa11111111"
        global_key  = "site_list/table:hash=globalhashabcd"

        fake_redis.seed(org5_key,   {"status": "success"})
        fake_redis.seed(global_key, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": 5},
            )

        assert not fake_redis.has_key(org5_key),   "org=5 key must be deleted"
        assert fake_redis.has_key(global_key),      "global unscoped key must survive"

    @pytest.mark.asyncio
    async def test_bulk_org_invalidation_fans_out_to_all_listed_orgs(self):
        """Passing a list of org_ids removes each org's cached entries."""
        fake_redis = FakeRedis()

        org1_key  = "site_list/table:org_id=1:hash=aaa"
        org2_key  = "site_list/table:org_id=2:hash=bbb"
        org3_key  = "site_list/table:org_id=3:hash=ccc"

        for k in (org1_key, org2_key, org3_key):
            fake_redis.seed(k, {"status": "success"})

        with _patched_redis(fake_redis):
            await invalidate_cache_for_entities(
                keys=["site_list/table"],
                invalidation_params={"org_id": [1, 2]},
            )

        assert not fake_redis.has_key(org1_key), "org=1 must be cleared"
        assert not fake_redis.has_key(org2_key), "org=2 must be cleared"
        assert fake_redis.has_key(org3_key),     "org=3 must survive"


# ---------------------------------------------------------------------------
# with_cache — regression guard for existing behaviour
# ---------------------------------------------------------------------------

class TestWithCacheRegressions:
    """
    Quick regression tests to confirm that the shared-helper changes in Fix 1
    and Fix 2 did not break the @with_cache decorator.
    """

    @pytest.mark.asyncio
    async def test_cache_miss_writes_to_redis(self):
        fake_redis = FakeRedis()
        call_count = 0

        @with_cache(key="test/family", invalidation_keys=["entity_id"])
        async def route_fn(entity_id: str, db, user_context):
            nonlocal call_count
            call_count += 1
            return _ok(entity_id=entity_id)

        with _patched_redis(fake_redis):
            await route_fn(entity_id="e1", db=None, user_context=None)
            await asyncio.sleep(0)

        assert call_count == 1
        assert any("setex:" in c for c in fake_redis.get_calls())

    @pytest.mark.asyncio
    async def test_cache_hit_skips_handler(self):
        fake_redis = FakeRedis()
        cache_key = _generate_cache_key("test/family", ["entity_id"],
                                        entity_id="e1", db=None, user_context=None)
        fake_redis.seed(cache_key, {"status": "success", "message": "ok", "data": {"v": 42}})

        handler_called = False

        @with_cache(key="test/family", invalidation_keys=["entity_id"])
        async def route_fn(entity_id: str, db, user_context):
            nonlocal handler_called
            handler_called = True
            return _ok()

        with _patched_redis(fake_redis):
            result = await route_fn(entity_id="e1", db=None, user_context=None)

        assert not handler_called
        assert result["data"]["v"] == 42

    @pytest.mark.asyncio
    async def test_error_response_not_cached(self):
        fake_redis = FakeRedis()
        call_count = 0

        @with_cache(key="test/family", invalidation_keys=["entity_id"])
        async def route_fn(entity_id: str, db, user_context):
            nonlocal call_count
            call_count += 1
            return _err()

        with _patched_redis(fake_redis):
            await route_fn(entity_id="e1", db=None, user_context=None)
            await asyncio.sleep(0)
            await route_fn(entity_id="e1", db=None, user_context=None)
            await asyncio.sleep(0)

        assert call_count == 2, "error must not be cached; handler called both times"
        assert not any("setex:" in c for c in fake_redis.get_calls())

    @pytest.mark.asyncio
    async def test_different_entities_use_different_keys(self):
        """No cross-entity data bleed."""
        fake_redis = FakeRedis()
        key_x = _generate_cache_key("test/family", ["entity_id"],
                                    entity_id="X", db=None, user_context=None)
        key_y = _generate_cache_key("test/family", ["entity_id"],
                                    entity_id="Y", db=None, user_context=None)
        assert key_x != key_y, "different entity_ids must produce different cache keys"

        fake_redis.seed(key_x, {"status": "success", "message": "ok", "data": {"val": "x"}})
        fake_redis.seed(key_y, {"status": "success", "message": "ok", "data": {"val": "y"}})

        @with_cache(key="test/family", invalidation_keys=["entity_id"])
        async def route_fn(entity_id: str, db, user_context):
            return _ok()

        with _patched_redis(fake_redis):
            r_x = await route_fn(entity_id="X", db=None, user_context=None)
            r_y = await route_fn(entity_id="Y", db=None, user_context=None)

        assert r_x["data"]["val"] == "x"
        assert r_y["data"]["val"] == "y"

    @pytest.mark.asyncio
    async def test_redis_unavailable_handler_still_runs(self):
        call_count = 0

        @with_cache(key="test/family", invalidation_keys=["entity_id"])
        async def route_fn(entity_id: str, db, user_context):
            nonlocal call_count
            call_count += 1
            return _ok()

        with patch("common.cache.route_cache.get_redis_client",
                   new=AsyncMock(side_effect=ConnectionError("Redis down"))):
            result = await route_fn(entity_id="e1", db=None, user_context=None)

        assert call_count == 1
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_empty_invalidation_keys_uses_hash_only_key(self):
        """Global caches (invalidation_keys=[]) get a hash-only key with no entity prefix."""
        key = _generate_cache_key("trial_finder_dashboard", [],
                                  some_filter="x", db=None, user_context=None)
        assert "hash=" in key
        assert ":" not in key.split("hash=")[0].rstrip(":"), \
            "no entity prefix expected for empty invalidation_keys"


# ---------------------------------------------------------------------------
# Manual success-gate pattern
# Mirrors the guard added to toggle_org_site_association_is_public:
# manual invalidation must check result.status before evicting caches.
# ---------------------------------------------------------------------------

class TestManualSuccessGatePattern:
    """
    Tests the pattern used in routes that do manual cache invalidation after
    calling a handler.  The guard checks result.status == 'success' before
    running any invalidate_cache_for_entities calls.
    """

    @pytest.mark.asyncio
    async def test_manual_invalidation_skipped_on_error_response(self):
        """
        Simulate what toggle_org_site_association_is_public now does:
        call handler, check status, only invalidate on success.
        An ERROR response must leave all caches intact.
        """
        fake_redis = FakeRedis()
        cache_key = "profile/site/managing_orgs:profile_id=site-abc:hash=xxxx"
        fake_redis.seed(cache_key, {"status": "success"})

        async def mock_handler_returning_error():
            return _err("Association not found")

        result = await mock_handler_returning_error()

        # Guard: only invalidate when result.status == success
        result_status = getattr(result, "status", None)
        status_value = result_status.value if hasattr(result_status, "value") else str(result_status) if result_status is not None else None
        if status_value == "success":
            with _patched_redis(fake_redis):
                await invalidate_cache_for_entities(
                    keys=["profile/site/managing_orgs"],
                    invalidation_params={"profile_id": "site-abc"},
                )

        assert fake_redis.has_key(cache_key), \
            "ERROR handler result must not trigger manual cache invalidation"

    @pytest.mark.asyncio
    async def test_manual_invalidation_runs_on_success_response(self):
        """
        The same guard: SUCCESS response allows the manual invalidation to proceed.
        """
        fake_redis = FakeRedis()
        cache_key = "profile/site/managing_orgs:profile_id=site-xyz:hash=yyyy"
        fake_redis.seed(cache_key, {"status": "success"})

        async def mock_handler_returning_success():
            return _ok()

        result = await mock_handler_returning_success()

        result_status = getattr(result, "status", None)
        status_value = result_status.value if hasattr(result_status, "value") else str(result_status) if result_status is not None else None
        if status_value == "success":
            with _patched_redis(fake_redis):
                await invalidate_cache_for_entities(
                    keys=["profile/site/managing_orgs"],
                    invalidation_params={"profile_id": "site-xyz"},
                )

        assert not fake_redis.has_key(cache_key), \
            "SUCCESS handler result must allow manual cache invalidation to run"
