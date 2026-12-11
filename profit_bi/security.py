import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import settings
from .models import User, UserSession

_password_hash = PasswordHash.recommended()


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:  # noqa: BLE001 - hash inválido/corrompido deve negar o login
        return False


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_email(value: str) -> str | None:
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def validate_password(password: str) -> str | None:
    if len(password) < 8:
        return "A senha deve ter pelo menos 8 caracteres."
    if len(password) > settings.max_password_length:
        return f"A senha deve ter no máximo {settings.max_password_length} caracteres."
    return None


def client_ip(request: Request) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            parts = [part.strip() for part in forwarded.split(",") if part.strip()]
            if parts:
                # O proxy confiável acrescenta o IP real ao final. Com N proxies
                # confiáveis, o cliente é o N-ésimo valor a partir da direita.
                index = -min(settings.trusted_proxy_count, len(parts))
                return parts[index]
    return request.client.host if request.client else "unknown"


def cleanup_expired_sessions(db: Session, user_id=None) -> None:
    statement = delete(UserSession).where(UserSession.expires_at <= utcnow())
    if user_id is not None:
        statement = statement.where(UserSession.user_id == user_id)
    db.execute(statement)


def create_session(db: Session, user: User, request: Request) -> tuple[str, UserSession]:
    cleanup_expired_sessions(db, user.id)
    token = generate_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token=generate_token(),
        expires_at=utcnow() + timedelta(seconds=settings.session_max_age_seconds),
        ip_address=client_ip(request)[:64],
        user_agent=(request.headers.get("user-agent") or "")[:1000],
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return token, session


def get_session_by_token(db: Session, token: str | None) -> UserSession | None:
    if not token:
        return None
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_token(token),
            UserSession.expires_at > utcnow(),
        )
    )
    if session is None:
        return None
    return session


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/")


PREAUTH_CSRF_COOKIE = "profitbi_preauth_csrf"


def get_preauth_csrf_token(request: Request) -> tuple[str, bool]:
    token = request.cookies.get(PREAUTH_CSRF_COOKIE)
    if token and len(token) >= 32:
        return token, False
    return generate_token(), True


def verify_preauth_csrf(cookie_token: str | None, form_token: str | None) -> bool:
    if not cookie_token or not form_token:
        return False
    return hmac.compare_digest(cookie_token, form_token)


def set_preauth_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=PREAUTH_CSRF_COOKIE,
        value=token,
        max_age=3600,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def clear_preauth_csrf_cookie(response: Response) -> None:
    response.delete_cookie(PREAUTH_CSRF_COOKIE, path="/")


async def verify_csrf(request: Request, session: UserSession) -> None:
    token = request.headers.get("x-csrf-token")
    if not token:
        form = await request.form()
        token = form.get("csrf_token")
    if not isinstance(token, str) or not hmac.compare_digest(token, session.csrf_token):
        raise HTTPException(status_code=403, detail="Token CSRF inválido. Recarregue a página.")


def share_cookie_name(token: str) -> str:
    return f"profitbi_share_{token}"


def sign_share_access(token: str, password_hash: str | None) -> str:
    # O hash da senha entra na assinatura para que a troca/remoção da senha
    # invalide cookies de acesso emitidos anteriormente.
    payload = f"share:{token}:{password_hash or ''}".encode()
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()


def verify_share_access(
    token: str,
    password_hash: str | None,
    value: str | None,
) -> bool:
    if not value:
        return False
    return hmac.compare_digest(value, sign_share_access(token, password_hash))


def set_share_cookie(
    response: Response,
    token: str,
    password_hash: str | None,
) -> None:
    response.set_cookie(
        key=share_cookie_name(token),
        value=sign_share_access(token, password_hash),
        max_age=settings.share_cookie_max_age_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
