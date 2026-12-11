from datetime import UTC, datetime, timedelta

from conftest import register_user
from sqlalchemy import select
from starlette.requests import Request

from profit_bi.config import settings
from profit_bi.database import SessionLocal
from profit_bi.models import User, UserSession
from profit_bi.security import cleanup_expired_sessions, client_ip
from profit_bi.services.rate_limit import check_rate_limit, reset_rate_limits


def make_request(forwarded_for: str | None = None) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_client_ip_ignores_forwarded_header_by_default(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    assert client_ip(make_request("203.0.113.9")) == "127.0.0.1"


def test_client_ip_uses_last_trusted_proxy_value(monkeypatch):
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    assert client_ip(make_request("spoofed, 203.0.113.9")) == "203.0.113.9"


def test_cleanup_expired_sessions(client):
    assert register_user(client).status_code == 303
    db = SessionLocal()
    try:
        user = db.scalar(select(User))
        expired = UserSession(
            user_id=user.id,
            token_hash="a" * 64,
            csrf_token="b" * 64,
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
        db.add(expired)
        db.commit()
        cleanup_expired_sessions(db, user.id)
        db.commit()
        assert db.scalar(select(UserSession).where(UserSession.token_hash == "a" * 64)) is None
    finally:
        db.close()


def test_rate_limit_blocks_after_limit():
    reset_rate_limits()
    assert check_rate_limit("unit-test", 2, 60) is True
    assert check_rate_limit("unit-test", 2, 60) is True
    assert check_rate_limit("unit-test", 2, 60) is False
    reset_rate_limits()
