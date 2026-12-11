from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_optional_session, require_session
from ..models import User, UserSession, Workspace
from ..security import (
    clear_session_cookie,
    client_ip,
    create_session,
    hash_password,
    normalize_email,
    set_session_cookie,
    validate_password,
    verify_csrf,
    verify_password,
)
from ..services.rate_limit import check_rate_limit
from ..templating import base_context, templates

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


@router.get("/login")
def login_page(
    request: Request,
    session: UserSession | None = Depends(get_optional_session),
):
    if session:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(
        request,
        "auth/login.html",
        base_context(request, session),
    )


@router.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
    session: UserSession | None = Depends(get_optional_session),
):
    if session:
        return RedirectResponse("/dashboard", status_code=303)

    email_normalized = normalize_email(email)
    if not email_normalized or not password:
        return templates.TemplateResponse(
            request,
            "auth/login.html",
            base_context(request, session, error="Informe um e-mail e uma senha válidos.", email=email),
            status_code=400,
        )

    ip = client_ip(request)
    if not check_rate_limit(f"login:ip:{ip}", 15, 60):
        return templates.TemplateResponse(
            request,
            "auth/login.html",
            base_context(
                request,
                session,
                error="Muitas tentativas. Aguarde um minuto e tente novamente.",
                email=email,
            ),
            status_code=429,
        )

    user = db.scalar(select(User).where(func.lower(User.email) == email_normalized))
    if user is None or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            request,
            "auth/login.html",
            base_context(request, session, error="E-mail ou senha inválidos.", email=email),
            status_code=400,
        )

    token, _ = create_session(db, user, request)
    response = RedirectResponse("/dashboard", status_code=303)
    set_session_cookie(response, token)
    return response


@router.get("/register")
def register_page(
    request: Request,
    session: UserSession | None = Depends(get_optional_session),
):
    if session:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(
        request,
        "auth/register.html",
        base_context(request, session),
    )


@router.post("/register")
def register(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    password_confirm: str = Form(...),
    db: Session = Depends(get_db),
    session: UserSession | None = Depends(get_optional_session),
):
    if session:
        return RedirectResponse("/dashboard", status_code=303)

    name = " ".join(name.split()).strip()
    email_normalized = normalize_email(email)
    form_values = {"name": name, "email": email}

    def render_error(message: str, status_code: int = 400):
        return templates.TemplateResponse(
            request,
            "auth/register.html",
            base_context(request, session, error=message, **form_values),
            status_code=status_code,
        )

    if not name or len(name) > 120:
        return render_error("Informe um nome válido.")
    if not email_normalized:
        return render_error("Informe um e-mail válido.")
    password_error = validate_password(password)
    if password_error:
        return render_error(password_error)
    if password != password_confirm:
        return render_error("As senhas não conferem.")

    if not check_rate_limit(f"register:ip:{client_ip(request)}", 5, 300):
        return render_error("Muitas tentativas. Aguarde alguns minutos.", 429)

    exists = db.scalar(select(User.id).where(func.lower(User.email) == email_normalized))
    if exists:
        return render_error("Já existe uma conta com este e-mail.")

    user = User(
        name=name,
        email=email_normalized,
        password_hash=hash_password(password),
    )
    db.add(user)
    try:
        db.flush()
        db.add(Workspace(owner_id=user.id, name=f"{name.split()[0]} Workspace"))
        db.commit()
    except IntegrityError:
        db.rollback()
        return render_error("Já existe uma conta com este e-mail.")

    db.refresh(user)
    token, _ = create_session(db, user, request)
    response = RedirectResponse("/dashboard", status_code=303)
    set_session_cookie(response, token)
    return response


@router.post("/logout")
async def logout(
    request: Request,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    db.delete(session)
    db.commit()
    response = RedirectResponse("/login?ok=Você saiu da sua conta.", status_code=303)
    clear_session_cookie(response)
    return response
