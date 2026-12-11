from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates

from .config import settings
from .models import User, UserSession

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["app_name"] = settings.app_name
templates.env.globals["base_url"] = settings.base_url.rstrip("/")
templates.env.globals["current_year"] = datetime.now().year


def _format_datetime(value: datetime | None, fmt: str = "%d/%m/%Y %H:%M") -> str:
    if value is None:
        return "—"
    return value.strftime(fmt)


def _format_date(value: datetime | None) -> str:
    return _format_datetime(value, "%d/%m/%Y")


templates.env.filters["datetime"] = _format_datetime
templates.env.filters["date"] = _format_date


def base_context(
    request: Request,
    session: UserSession | None = None,
    user: User | None = None,
    **extra: Any,
) -> dict:
    if user is None and session is not None:
        user = session.user
    context = {
        "request": request,
        "user": user,
        "session": session,
        "csrf_token": session.csrf_token if session else "",
        "ok_message": request.query_params.get("ok"),
        "error_message": request.query_params.get("error"),
        "share_url": request.query_params.get("share_url"),
        **extra,
    }
    return context
