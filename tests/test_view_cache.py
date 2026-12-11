from profit_bi.services.view_cache import clear_view_cache, get_cached, set_cached


def test_view_cache_roundtrip_and_expiry(monkeypatch):
    clear_view_cache()
    monkeypatch.setattr("profit_bi.services.view_cache.time.monotonic", lambda: 100.0)
    set_cached("key", {"value": 1}, ttl_seconds=10)
    assert get_cached("key") == {"value": 1}

    monkeypatch.setattr("profit_bi.services.view_cache.time.monotonic", lambda: 111.0)
    assert get_cached("key") is None
    clear_view_cache()
