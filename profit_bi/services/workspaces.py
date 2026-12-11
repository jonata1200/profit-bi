from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from ..models import User, Workspace


def get_or_create_workspace(db: Session, user: User) -> Workspace:
    workspace = db.scalar(
        select(Workspace)
        .where(Workspace.owner_id == user.id, Workspace.deleted_at.is_(None))
        .order_by(asc(Workspace.created_at))
        .limit(1)
    )
    if workspace:
        return workspace

    workspace = Workspace(owner_id=user.id, name=f"{user.name.split()[0]} Workspace")
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace
