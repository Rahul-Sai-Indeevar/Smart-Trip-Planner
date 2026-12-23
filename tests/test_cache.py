import pytest

from planner.cache import TTLCache


def test_ttl_cache_serves_hits_until_expiry_then_reloads():
    now = [100.0]
    cache = TTLCache(max_entries=4, clock=lambda: now[0])
    loads = []

    def loader():
        loads.append(now[0])
        return f"value-{len(loads)}"

    assert cache.get_or_load("key", loader, ttl_seconds=10) == "value-1"
    now[0] = 109.5
    assert cache.get_or_load("key", loader, ttl_seconds=10) == "value-1"
    assert loads == [100.0]

    now[0] = 110.0
    assert cache.get_or_load("key", loader, ttl_seconds=10) == "value-2"
    assert loads == [100.0, 110.0]
    assert cache.get("missing", "fallback") == "fallback"


def test_ttl_cache_evicts_least_recently_used_and_clears():
    now = [200.0]
    cache = TTLCache(max_entries=2, clock=lambda: now[0])

    cache.set("a", 1, ttl_seconds=60)
    cache.set("b", 2, ttl_seconds=60)
    assert cache.get("a") == 1
    cache.set("c", 3, ttl_seconds=60)

    assert cache.get("a") == 1
    assert cache.get("b") is None
    assert cache.get("c") == 3
    assert len(cache) == 2

    now[0] = 260.0
    assert len(cache) == 0
    cache.set("d", 4, ttl_seconds=60)
    cache.clear()
    assert cache.get("d") is None


def test_ttl_cache_disables_caching_for_zero_or_negative_ttl():
    now = [300.0]
    cache = TTLCache(max_entries=2, clock=lambda: now[0])
    loads = []

    def loader():
        loads.append(now[0])
        return len(loads)

    assert cache.get_or_load("key", loader, ttl_seconds=0) == 1
    assert cache.get_or_load("key", loader, ttl_seconds=-5) == 2
    assert loads == [300.0, 300.0]
    assert len(cache) == 0

    cache.set("key", "cached", ttl_seconds=60)
    assert cache.get("key") == "cached"
    cache.set("key", "stale", ttl_seconds=0)
    assert cache.get("key") is None


def test_ttl_cache_does_not_cache_loader_failures():
    now = [400.0]
    cache = TTLCache(max_entries=2, clock=lambda: now[0])
    attempts = 0

    def failing_loader():
        nonlocal attempts
        attempts += 1
        raise RuntimeError("database unavailable")

    for _ in range(2):
        with pytest.raises(RuntimeError, match="database unavailable"):
            cache.get_or_load("key", failing_loader, ttl_seconds=60)

    assert attempts == 2
    assert cache.get("key") is None
    assert len(cache) == 0
