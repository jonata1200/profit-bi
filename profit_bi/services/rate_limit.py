from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_entries: dict[str, tuple[int, float]] = {}


def reset_rate_limits() -> None:
    with _lock:
        _entries.clear()


def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    """Retorna True quando a requisição é permitida.

    Implementação em memória, adequada para o MVP com um único processo.
    Para múltiplas instâncias, trocar por Redis.
    """
    now = time.monotonic()
    with _lock:
        count, reset_at = _entries.get(key, (0, now + window_seconds))
        if now > reset_at:
            count, reset_at = 0, now + window_seconds
        count += 1
        _entries[key] = (count, reset_at)
        if len(_entries) > 10_000:
            expired = [k for k, (_, reset) in _entries.items() if now > reset]
            for expired_key in expired:
                _entries.pop(expired_key, None)
        return count <= limit
