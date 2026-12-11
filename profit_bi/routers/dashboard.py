from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime, time, timedelta
from urllib.parse import quote_plus

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import RedirectResponse
from sqlalchemy import func, insert, or_, select, update
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..database import get_db
from ..dependencies import require_session
from ..models import Dashboard, Dataset, DatasetRow, UserSession
from ..security import (
    hash_password,
    verify_csrf,
)
from ..services.ai import build_dashboard_from_dataset
from ..services.dashboard_view import build_view_for_dashboard
from ..services.etl import (
    COLUMN_TYPES,
    ETLError,
    apply_mapping,
    delete_parsed_upload,
    load_parsed_upload,
    parse_upload,
    store_parsed_upload,
)
from ..services.rate_limit import check_rate_limit
from ..services.share import parse_uuid
from ..services.workspaces import get_or_create_workspace
from ..templating import base_context, templates

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _get_dataset(db: Session, workspace_id, dataset_id: str) -> Dataset:
    dataset_uuid = parse_uuid(dataset_id)
    if dataset_uuid is None:
        raise HTTPException(status_code=404, detail="Dataset não encontrado.")
    dataset = db.scalar(
        select(Dataset).where(
            Dataset.id == dataset_uuid,
            Dataset.workspace_id == workspace_id,
        )
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset não encontrado.")
    return dataset


def _get_dashboard(db: Session, dataset: Dataset) -> Dashboard | None:
    return db.scalar(
        select(Dashboard).where(
            Dashboard.dataset_id == dataset.id,
            Dashboard.deleted_at.is_(None),
        )
    )


def _recover_stale_generation(db: Session, dashboard: Dashboard) -> Dashboard:
    """Marca como erro uma geração que ficou presa além do timeout."""
    if dashboard.status != "processing" or dashboard.updated_at is None:
        return dashboard

    updated_at = dashboard.updated_at
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.ai_generation_timeout_seconds)
    if updated_at < cutoff:
        dashboard.status = "error"
        dashboard.error_log = "A geração anterior expirou. Tente novamente."
        db.commit()
    return dashboard


HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _clean_color(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    value = value.strip()
    if HEX_COLOR_RE.fullmatch(value):
        return value.lower()
    return fallback


def _upload_error(
    request: Request,
    session: UserSession,
    message: str,
    status_code: int = 400,
):
    return templates.TemplateResponse(
        request,
        "dashboard/upload.html",
        base_context(
            request,
            session,
            active_page="upload",
            error=message,
            max_upload_size_mb=settings.max_upload_size_mb,
            max_rows=settings.max_rows,
        ),
        status_code=status_code,
    )


@router.get("")
def dashboard_home(
    request: Request,
    page: int = 1,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    user = session.user
    workspace = get_or_create_workspace(db, user)
    per_page = max(1, settings.dashboard_page_size)
    total_datasets = (
        db.scalar(
            select(func.count())
            .select_from(Dataset)
            .where(Dataset.workspace_id == workspace.id)
        )
        or 0
    )
    total_pages = max(1, (total_datasets + per_page - 1) // per_page)
    page = min(max(page, 1), total_pages)

    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.workspace_id == workspace.id)
        .options(selectinload(Dataset.dashboard))
        .order_by(Dataset.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    ).all()

    ready = (
        db.scalar(
            select(func.count())
            .select_from(Dataset)
            .join(Dashboard, Dashboard.dataset_id == Dataset.id)
            .where(
                Dataset.workspace_id == workspace.id,
                Dashboard.status == "ready",
                Dashboard.deleted_at.is_(None),
            )
        )
        or 0
    )
    shared = (
        db.scalar(
            select(func.count())
            .select_from(Dataset)
            .join(Dashboard, Dashboard.dataset_id == Dataset.id)
            .where(
                Dataset.workspace_id == workspace.id,
                Dashboard.public_share_token.is_not(None),
                Dashboard.deleted_at.is_(None),
            )
        )
        or 0
    )
    total_rows = (
        db.scalar(
            select(func.coalesce(func.sum(Dataset.row_count), 0)).where(
                Dataset.workspace_id == workspace.id
            )
        )
        or 0
    )

    return templates.TemplateResponse(
        request,
        "dashboard/index.html",
        base_context(
            request,
            session,
            workspace=workspace,
            datasets=datasets,
            stats={
                "datasets": int(total_datasets),
                "ready": int(ready),
                "shared": int(shared),
                "rows": int(total_rows),
            },
            pagination={
                "page": page,
                "total_pages": total_pages,
                "total": int(total_datasets),
                "per_page": per_page,
            },
            active_page="dashboard",
        ),
    )


@router.get("/upload")
def upload_page(
    request: Request,
    session: UserSession = Depends(require_session),
):
    return templates.TemplateResponse(
        request,
        "dashboard/upload.html",
        base_context(
            request,
            session,
            active_page="upload",
            max_upload_size_mb=settings.max_upload_size_mb,
            max_rows=settings.max_rows,
        ),
    )


@router.post("/upload")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    primary_color: str = Form("#4F46E5"),
    secondary_color: str = Form("#06B6D4"),
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    user = session.user
    if not check_rate_limit(f"upload:{user.id}", 10, 60):
        return _upload_error(
            request,
            session,
            "Muitos uploads em sequência. Aguarde um minuto.",
            status_code=429,
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if file.size is not None and file.size > max_bytes:
        return _upload_error(
            request,
            session,
            f"Arquivo muito grande. Máximo de {settings.max_upload_size_mb} MB.",
            status_code=413,
        )

    filename = file.filename or "arquivo"
    # Lê no máximo max_bytes + 1 para detectar arquivos maiores sem carregar
    # o conteúdo inteiro na memória.
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        return _upload_error(
            request,
            session,
            f"Arquivo muito grande. Máximo de {settings.max_upload_size_mb} MB.",
            status_code=413,
        )

    try:
        parsed = parse_upload(filename, content)
    except ETLError as exc:
        return _upload_error(request, session, str(exc), status_code=400)

    primary = _clean_color(primary_color, "#4F46E5")
    secondary = _clean_color(secondary_color, "#06B6D4")
    upload_id = store_parsed_upload(str(user.id), parsed, primary, secondary)

    return templates.TemplateResponse(
        request,
        "dashboard/upload_preview.html",
        base_context(
            request,
            session,
            active_page="upload",
            upload_id=upload_id,
            filename=parsed.filename,
            columns=parsed.columns,
            sample_rows=parsed.rows[:5],
            mapping=parsed.mapping,
            row_count=len(parsed.rows),
            column_count=len(parsed.columns),
            sheet_names=parsed.sheet_names,
            primary_color=primary,
            secondary_color=secondary,
        ),
    )


@router.post("/upload/process")
async def process_upload(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    form = await request.form()
    upload_id = str(form.get("upload_id") or "")
    user = session.user
    workspace = get_or_create_workspace(db, user)

    if not check_rate_limit(f"upload-process:{user.id}", 10, 60):
        raise HTTPException(status_code=429, detail="Muitas requisições. Aguarde um minuto.")

    try:
        payload = load_parsed_upload(upload_id, str(user.id))
        columns = payload.get("columns") or []
        mapping = {}
        for index, column in enumerate(columns):
            kind = str(form.get(f"map_{index}") or "category")
            mapping[column] = kind if kind in COLUMN_TYPES else "category"

        if not any(kind != "ignore" for kind in mapping.values()):
            raise ETLError("Selecione pelo menos uma coluna para processar.")

        rows = apply_mapping(payload.get("rows") or [], mapping)
        if not rows:
            raise ETLError("Nenhuma linha restou após o mapeamento das colunas.")
    except ETLError as exc:
        return templates.TemplateResponse(
            request,
            "dashboard/upload.html",
            base_context(
                request,
                session,
                active_page="upload",
                error=str(exc),
                max_upload_size_mb=settings.max_upload_size_mb,
                max_rows=settings.max_rows,
            ),
            status_code=400,
        )

    filename = str(payload.get("filename") or "dataset")
    display_name = filename.rsplit(".", 1)[0][:255] or "Dataset"
    primary = _clean_color(str(form.get("primary_color") or ""), "#4F46E5")
    secondary = _clean_color(str(form.get("secondary_color") or ""), "#06B6D4")

    dataset = Dataset(
        workspace_id=workspace.id,
        name=display_name,
        original_filename=filename,
        status="processing",
        row_count=len(rows),
    )
    db.add(dataset)
    db.flush()

    try:
        for start in range(0, len(rows), 1_000):
            chunk = rows[start : start + 1_000]
            db.execute(
                insert(DatasetRow),
                [
                    {"id": uuid.uuid4(), "dataset_id": dataset.id, "row_data": row}
                    for row in chunk
                ],
            )
        dataset.status = "ready"
        dashboard = Dashboard(
            workspace_id=workspace.id,
            dataset_id=dataset.id,
            name=display_name,
            layout_config={
                "brandColors": {"primary": primary, "secondary": secondary},
            },
            status="pending",
        )
        db.add(dashboard)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Erro ao processar upload")
        raise HTTPException(status_code=500, detail="Erro ao salvar o dataset.") from exc

    delete_parsed_upload(upload_id)
    background_tasks.add_task(build_dashboard_from_dataset, str(dashboard.id))
    return RedirectResponse(f"/dashboard/bi/{dataset.id}", status_code=303)


@router.get("/bi/{dataset_id}")
def bi_page(
    request: Request,
    dataset_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    user = session.user
    workspace = get_or_create_workspace(db, user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    dashboard = _get_dashboard(db, dataset)
    if dashboard is None:
        dashboard = Dashboard(
            workspace_id=workspace.id,
            dataset_id=dataset.id,
            name=dataset.name,
            layout_config={
                "brandColors": {"primary": "#4F46E5", "secondary": "#06B6D4"},
            },
            status="pending",
        )
        db.add(dashboard)
        db.commit()
        db.refresh(dashboard)
        # Dataset legado/importado sem dashboard: dispara a geração para não
        # deixar a página em polling infinito.
        background_tasks.add_task(build_dashboard_from_dataset, str(dashboard.id))

    dashboard = _recover_stale_generation(db, dashboard)

    if dashboard.status in {"pending", "processing"}:
        return templates.TemplateResponse(
            request,
            "dashboard/pending.html",
            base_context(
                request,
                session,
                active_page="dashboard",
                dataset=dataset,
                dashboard=dashboard,
            ),
        )

    if dashboard.status == "error":
        return templates.TemplateResponse(
            request,
            "dashboard/bi.html",
            base_context(
                request,
                session,
                active_page="dashboard",
                dataset=dataset,
                dashboard=dashboard,
                generation_error=dashboard.error_log or "Não foi possível gerar o dashboard.",
                view=None,
            ),
        )

    view = build_view_for_dashboard(db, dashboard, request.query_params)
    share_url = (
        f"{settings.base_url.rstrip('/')}/share/{dashboard.public_share_token}"
        if dashboard.public_share_token
        else None
    )
    return templates.TemplateResponse(
        request,
        "dashboard/bi.html",
        base_context(
            request,
            session,
            active_page="dashboard",
            dataset=dataset,
            dashboard=dashboard,
            view=view,
            share_url=share_url,
            share_expires_at=dashboard.share_expires_at,
            has_share_password=bool(dashboard.share_password_hash),
        ),
    )


@router.post("/bi/{dataset_id}/generate")
async def generate_dashboard(
    request: Request,
    dataset_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    dashboard = _get_dashboard(db, dataset)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard não encontrado.")
    if not check_rate_limit(f"generate:{session.user.id}", 5, 60):
        return RedirectResponse(
            f"/dashboard/bi/{dataset.id}?error={quote_plus('Aguarde antes de gerar novamente.')}",
            status_code=303,
        )

    cutoff = datetime.now(UTC) - timedelta(seconds=settings.ai_generation_timeout_seconds)
    locked = db.execute(
        update(Dashboard)
        .where(
            Dashboard.id == dashboard.id,
            or_(Dashboard.status != "processing", Dashboard.updated_at < cutoff),
        )
        .values(status="pending", error_log=None, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if locked.rowcount == 0:
        return RedirectResponse(
            f"/dashboard/bi/{dataset.id}?error={quote_plus('Já existe uma geração em andamento.')}",
            status_code=303,
        )

    background_tasks.add_task(build_dashboard_from_dataset, str(dashboard.id))
    return RedirectResponse(f"/dashboard/bi/{dataset.id}", status_code=303)


@router.get("/bi/{dataset_id}/status")
def generation_status(
    request: Request,
    dataset_id: str,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    dashboard = _get_dashboard(db, dataset)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard não encontrado.")
    dashboard = _recover_stale_generation(db, dashboard)

    if dashboard.status == "ready":
        response = templates.TemplateResponse(
            request,
            "dashboard/_generation_ready.html",
            base_context(request, session),
        )
        response.headers["HX-Redirect"] = f"/dashboard/bi/{dataset.id}"
        return response

    if dashboard.status == "error":
        return templates.TemplateResponse(
            request,
            "dashboard/_generation_error.html",
            base_context(
                request,
                session,
                dataset=dataset,
                dashboard=dashboard,
                generation_error=dashboard.error_log or "Não foi possível gerar o dashboard.",
            ),
        )

    return templates.TemplateResponse(
        request,
        "dashboard/_generation_pending.html",
        base_context(request, session, dataset=dataset, dashboard=dashboard),
    )


@router.post("/bi/{dataset_id}/share")
async def share_dashboard(
    request: Request,
    dataset_id: str,
    password: str = Form(""),
    expires_at: str = Form(""),
    remove_password: str = Form(""),
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    dashboard = _get_dashboard(db, dataset)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard não encontrado.")

    if dashboard.public_share_token is None:
        dashboard.public_share_token = uuid.uuid4()

    if remove_password:
        dashboard.share_password_hash = None
    elif password.strip():
        dashboard.share_password_hash = hash_password(password.strip())

    if expires_at.strip():
        try:
            parsed_date = datetime.strptime(expires_at.strip(), "%Y-%m-%d").date()
            dashboard.share_expires_at = datetime.combine(
                parsed_date, time(23, 59, 59), tzinfo=UTC
            )
        except ValueError:
            pass
    else:
        dashboard.share_expires_at = None

    db.commit()
    share_url = f"{settings.base_url.rstrip('/')}/share/{dashboard.public_share_token}"
    return RedirectResponse(
        f"/dashboard/bi/{dataset.id}?ok={quote_plus('Link público atualizado.')}"
        f"&share_url={quote_plus(share_url)}",
        status_code=303,
    )


@router.post("/bi/{dataset_id}/unshare")
async def unshare_dashboard(
    request: Request,
    dataset_id: str,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    dashboard = _get_dashboard(db, dataset)
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard não encontrado.")
    dashboard.public_share_token = None
    dashboard.share_password_hash = None
    dashboard.share_expires_at = None
    dashboard.share_view_count = 0
    db.commit()
    return RedirectResponse(
        f"/dashboard/bi/{dataset.id}?ok={quote_plus('Compartilhamento desativado.')}",
        status_code=303,
    )


@router.post("/datasets/{dataset_id}/rename")
async def rename_dataset(
    request: Request,
    dataset_id: str,
    name: str = Form(...),
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    new_name = " ".join(name.split()).strip()
    if not new_name:
        return RedirectResponse(
            f"/dashboard?error={quote_plus('Informe um nome válido.')}",
            status_code=303,
        )
    dataset.name = new_name[:255]
    dashboard = _get_dashboard(db, dataset)
    if dashboard:
        dashboard.name = dataset.name
    db.commit()
    return RedirectResponse(
        f"/dashboard?ok={quote_plus('Painel renomeado.')}",
        status_code=303,
    )


@router.post("/datasets/{dataset_id}/delete")
async def delete_dataset(
    request: Request,
    dataset_id: str,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    workspace = get_or_create_workspace(db, session.user)
    dataset = _get_dataset(db, workspace.id, dataset_id)
    db.delete(dataset)
    db.commit()
    return RedirectResponse(
        f"/dashboard?ok={quote_plus('Painel excluído permanentemente.')}",
        status_code=303,
    )


@router.get("/settings")
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    workspace = get_or_create_workspace(db, session.user)
    return templates.TemplateResponse(
        request,
        "dashboard/settings.html",
        base_context(
            request,
            session,
            active_page="settings",
            workspace=workspace,
        ),
    )


@router.post("/settings")
async def update_settings(
    request: Request,
    name: str = Form(...),
    phone: str = Form(""),
    date_of_birth: str = Form(""),
    gender: str = Form(""),
    db: Session = Depends(get_db),
    session: UserSession = Depends(require_session),
):
    await verify_csrf(request, session)
    user = session.user
    new_name = " ".join(name.split()).strip()
    if not new_name:
        return RedirectResponse(
            "/dashboard/settings?error=Informe um nome válido.", status_code=303
        )
    parsed_birthday = None
    if date_of_birth.strip():
        try:
            parsed_birthday = datetime.strptime(
                date_of_birth.strip(), "%Y-%m-%d"
            ).date()
        except ValueError:
            return RedirectResponse(
                f"/dashboard/settings?error={quote_plus('Data de nascimento inválida.')}",
                status_code=303,
            )
        if parsed_birthday > datetime.now(UTC).date():
            return RedirectResponse(
                f"/dashboard/settings?error={quote_plus('A data de nascimento não pode ser futura.')}",
                status_code=303,
            )

    user.name = new_name[:120]
    user.phone = phone.strip()[:40] or None
    user.gender = gender.strip()[:40] or None
    user.date_of_birth = parsed_birthday
    db.commit()
    return RedirectResponse(
        "/dashboard/settings?ok=Dados atualizados.", status_code=303
    )
