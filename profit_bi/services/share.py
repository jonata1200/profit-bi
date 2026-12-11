from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Dashboard


def parse_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


def get_dashboard_by_token(db: Session, token: str) -> Dashboard | None:
    token_uuid = parse_uuid(token)
    if token_uuid is None:
        return None
    return db.scalar(
        select(Dashboard).where(
            Dashboard.public_share_token == token_uuid,
            Dashboard.deleted_at.is_(None),
        )
    )


def share_is_expired(dashboard: Dashboard) -> bool:
    if dashboard.share_expires_at is None:
        return False
    expires_at = dashboard.share_expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at < datetime.now(UTC)
