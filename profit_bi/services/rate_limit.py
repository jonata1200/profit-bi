from __future__ import annotations

import logging
import threading
import time

from ..config import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_entries: dict[str, tuple[int, float]] = {}
_redis_client = None
_redis_lock = threading.Lock()
_redis_unavailable = False


def reset_rate_limits() -> None:
    with _lock:
        _entries.clear()


def _get_redis_client():
    global _redis_client, _redis_unavailable
    if not settings.redis_url or _redis_unavailable:
        return None
    if _redis_client is not None:
        return _redis_client
    with _redis_lock:
        if _redis_client is not None:
            return _redis_client
        try:
            import redis

            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
            client.ping()
            _redis_client = client
        except Exception as exc:  # noqa: BLE001 - indisponibilidade do Redis cai no fallback
            _redis_unavailable = True
            logger.warning("Redis indisponível para rate limit; usando memória: %s", exc)
    return _redis_client


def _check_local(key: str, limit: int, window_seconds: int) -> bool:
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


def _check_redis(key: str, limit: int, window_seconds: int) -> bool | None:
    client = _get_redis_client()
    if client is None:
        return None
    try:
        count = int(client.incr(key))
        if count == 1:
            client.expire(key, window_seconds)
        return count <= limit
    except Exception as exc:  # noqa: BLE001 - falha pontual do Redis usa fallback local
        logger.warning("Falha no Redis ao checar rate limit; usando memória: %s", exc)
        return None


def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    """Retorna True quando a requisição é permitida.

    Com REDIS_URL configurada, o contador é compartilhado entre workers e
    instâncias. Sem Redis, usa um mapa em memória adequado para um processo.
    """
    redis_result = _check_redis(key, limit, window_seconds)
    if redis_result is not None:
        return redis_result
    return _check_local(key, limit, window_seconds)
