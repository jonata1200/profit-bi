from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Dashboard, Dataset, DatasetRow
from .aggregation import build_dashboard_view
from .view_cache import get_cached, set_cached


def load_dataset_rows(db: Session, dataset_id, limit: int | None = None) -> list[dict]:
    query = (
        select(DatasetRow.row_data)
        .where(DatasetRow.dataset_id == dataset_id)
        .order_by(DatasetRow.created_at)
        .limit(limit or settings.max_dashboard_rows)
    )
    return [row for row in db.scalars(query).all()]


def _cache_key(
    dashboard: Dashboard,
    layout: Mapping,
    params: Mapping[str, str],
    primary: str,
    secondary: str,
) -> str:
    layout_hash = hashlib.sha256(
        json.dumps(layout, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    params_key = tuple(sorted((str(key), str(value)) for key, value in params.items()))
    return f"{dashboard.id}:{layout_hash}:{primary}:{secondary}:{params_key}"


def build_view_for_dashboard(
    db: Session,
    dashboard: Dashboard,
    params: Mapping[str, str],
) -> dict:
    dataset = db.get(Dataset, dashboard.dataset_id)
    layout = dashboard.layout_config or {}
    brand_colors = layout.get("brandColors") or layout.get("brand_colors") or {}
    primary = brand_colors.get("primary", "#4F46E5")
    secondary = brand_colors.get("secondary", "#06B6D4")

    key = _cache_key(dashboard, layout, params, primary, secondary)
    view = get_cached(key)
    if view is None:
        rows = load_dataset_rows(db, dashboard.dataset_id) if dataset else []
        view = build_dashboard_view(rows, layout, params, primary, secondary)
        set_cached(key, view, settings.view_cache_ttl_seconds)

    return {
        "dashboard": dashboard,
        "dataset": dataset,
        "layout": layout,
        "primary_color": primary,
        "secondary_color": secondary,
        **view,
    }
