from conftest import register_user
from sqlalchemy import select

from profit_bi.database import SessionLocal
from profit_bi.models import User
from profit_bi.services.workspaces import get_or_create_workspace


def test_get_or_create_workspace_is_idempotent(client):
    assert register_user(client).status_code == 303
    db = SessionLocal()
    try:
        user = db.scalar(select(User))
        first = get_or_create_workspace(db, user)
        second = get_or_create_workspace(db, user)
        assert first.id == second.id
    finally:
        db.close()
