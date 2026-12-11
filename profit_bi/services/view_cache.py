from __future__ import annotations

import threading
import time
from typing import Any

_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}


def clear_view_cache() -> None:
    with _lock:
        _cache.clear()


def get_cached(key: str) -> Any | None:
    now = time.monotonic()
    with _lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if now >= expires_at:
            _cache.pop(key, None)
            return None
        return value


def set_cached(
    key: str,
    value: Any,
    ttl_seconds: int,
    max_entries: int = 256,
) -> None:
    if ttl_seconds <= 0:
        return
    now = time.monotonic()
    with _lock:
        _cache[key] = (now + ttl_seconds, value)
        if len(_cache) <= max_entries:
            return
        expired = [item_key for item_key, (expires, _) in _cache.items() if expires <= now]
        for item_key in expired:
            _cache.pop(item_key, None)
        while len(_cache) > max_entries:
            oldest_key = min(_cache, key=lambda item_key: _cache[item_key][0])
            _cache.pop(oldest_key, None)
