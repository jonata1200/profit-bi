from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dashboard
from ..security import (
    client_ip,
    set_share_cookie,
    share_cookie_name,
    verify_password,
    verify_share_access,
)
from ..services.dashboard_view import build_view_for_dashboard
from ..services.rate_limit import check_rate_limit
from ..services.share import get_dashboard_by_token, share_is_expired
from ..templating import base_context, templates

router = APIRouter(prefix="/share", tags=["share"])


@router.get("/{token}")
def public_dashboard(
    request: Request,
    token: str,
    db: Session = Depends(get_db),
):
    dashboard = get_dashboard_by_token(db, token)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Link não encontrado.")

    if share_is_expired(dashboard):
        return templates.TemplateResponse(
            request,
            "share/expired.html",
            base_context(request, None),
            status_code=410,
        )

    if dashboard.share_password_hash:
        cookie = request.cookies.get(share_cookie_name(token))
        if not verify_share_access(token, dashboard.share_password_hash, cookie):
            return templates.TemplateResponse(
                request,
                "share/gate.html",
                base_context(request, None, token=token),
            )

    if dashboard.status in {"pending", "processing"}:
        return templates.TemplateResponse(
            request,
            "share/pending.html",
            base_context(request, None),
            status_code=202,
        )

    if dashboard.status == "error":
        return templates.TemplateResponse(
            request,
            "share/error.html",
            base_context(request, None),
            status_code=500,
        )

    view = build_view_for_dashboard(db, dashboard, request.query_params)
    db.execute(
        update(Dashboard)
        .where(Dashboard.id == dashboard.id)
        .values(share_view_count=func.coalesce(Dashboard.share_view_count, 0) + 1)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.refresh(dashboard)

    return templates.TemplateResponse(
        request,
        "share/view.html",
        base_context(
            request,
            None,
            token=token,
            view=view,
            dashboard=dashboard,
            dataset=view["dataset"],
        ),
    )


@router.post("/{token}/unlock")
def unlock_dashboard(
    request: Request,
    token: str,
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    if not check_rate_limit(f"share-unlock:{client_ip(request)}:{token}", 10, 60):
        return templates.TemplateResponse(
            request,
            "share/gate.html",
            base_context(
                request,
                None,
                token=token,
                error="Muitas tentativas. Aguarde um minuto.",
            ),
            status_code=429,
        )

    dashboard = get_dashboard_by_token(db, token)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Link não encontrado.")
    if share_is_expired(dashboard):
        return templates.TemplateResponse(
            request,
            "share/expired.html",
            base_context(request, None),
            status_code=410,
        )
    if not dashboard.share_password_hash or not verify_password(
        password, dashboard.share_password_hash
    ):
        return templates.TemplateResponse(
            request,
            "share/gate.html",
            base_context(request, None, token=token, error="Senha incorreta."),
            status_code=400,
        )

    response = RedirectResponse(f"/share/{token}", status_code=303)
    set_share_cookie(response, token, dashboard.share_password_hash)
    return response
