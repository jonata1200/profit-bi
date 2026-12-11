from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User, UserSession
from .security import get_session_by_token


class LoginRequired(Exception):
    """Sinaliza que a rota exige autenticação e deve redirecionar para /login."""


def get_optional_session(
    request: Request,
    db: Session = Depends(get_db),
) -> UserSession | None:
    token = request.cookies.get(settings.session_cookie_name)
    return get_session_by_token(db, token)


def get_current_user(
    session: UserSession | None = Depends(get_optional_session),
) -> User | None:
    return session.user if session else None


def require_session(
    session: UserSession | None = Depends(get_optional_session),
) -> UserSession:
    if session is None:
        raise LoginRequired()
    return session


def require_user(
    session: UserSession = Depends(require_session),
) -> User:
    return session.user
