from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from babel.numbers import format_currency, format_decimal

from .etl import parse_number

PALETTE = [
    "#4F46E5",
    "#06B6D4",
    "#8B5CF6",
    "#EC4899",
    "#F59E0B",
    "#10B981",
    "#F43F5E",
    "#14B8A6",
    "#F97316",
    "#A855F7",
    "#0EA5E9",
    "#84CC16",
]


def _get(config: Mapping[str, Any], *keys: str, default=None):
    for key in keys:
        if key in config and config[key] is not None:
            return config[key]
    return default


def _format_value(value: float, kind: str | None) -> str:
    if kind == "currency":
        return format_currency(value, "BRL", locale="pt_BR")
    if kind == "percentage":
        return format_decimal(value, format="#,##0.00", locale="pt_BR") + "%"
    return format_decimal(value, format="#,##0", locale="pt_BR")


def aggregate_kpi(rows: list[dict], config: Mapping[str, Any]) -> dict:
    column = _get(config, "metricColumn", "metric_column")
    aggregation = (_get(config, "aggregation", default="sum") or "sum").lower()
    kind = (_get(config, "format", default="number") or "number").lower()
    title = _get(config, "title", default=column or "KPI")

    values = [parse_number(row.get(column)) for row in rows] if column else []
    total = sum(values)
    count = len(rows)
    count_rows = bool(_get(config, "countRows", "count_rows", default=False))

    if aggregation == "count":
        if count_rows or not column:
            result = float(count)
        else:
            result = float(
                sum(1 for row in rows if row.get(column) not in (None, ""))
            )
    elif aggregation == "average":
        result = total / count if count else 0.0
    elif aggregation == "max":
        result = max(values) if values else 0.0
    elif aggregation == "min":
        result = min(values) if values else 0.0
    else:
        result = total

    if kind == "currency":
        icon = "dollar"
    elif aggregation == "count":
        icon = "chart"
    elif aggregation == "average":
        icon = "trending"
    else:
        icon = "cart"

    return {
        "title": title,
        "value": _format_value(result, kind),
        "numeric_value": result,
        "icon": icon,
        "format": kind,
        "aggregation": aggregation,
    }


def _sort_x(value: str):
    for dayfirst in (True, False):
        try:
            return pd.to_datetime(value, dayfirst=dayfirst).timestamp()
        except (ValueError, TypeError, OverflowError):
            continue
    return value


def aggregate_chart_data(rows: list[dict], config: Mapping[str, Any]) -> dict:
    x_column = _get(config, "xAxisColumn", "x_axis_column")
    y_column = _get(config, "yAxisColumn", "y_axis_column")
    chart_type = (_get(config, "type", default="bar") or "bar").lower()

    aggregated: dict[str, float] = {}
    valid_count = 0
    invalid_count = 0

    for row in rows:
        raw_x = row.get(x_column)
        raw_y = row.get(y_column)
        if raw_x is None:
            invalid_count += 1
            continue
        x_value = str(raw_x).strip()
        if not x_value or x_value.lower() in {"desconhecido", "unknown", "n/a", "null", "nan"}:
            invalid_count += 1
            continue

        valid_count += 1
        # Agrupa pelo valor completo para não misturar, por exemplo,
        # 01/01/2025 com 01/01/2026.
        aggregated[x_value] = aggregated.get(x_value, 0.0) + parse_number(raw_y)

    items = [{"x_value": key, "y_value": value} for key, value in aggregated.items()]
    if chart_type in {"line", "area"}:
        items.sort(key=lambda item: _sort_x(item["x_value"]))
    else:
        items.sort(key=lambda item: item["y_value"], reverse=True)

    if chart_type == "pie" and len(items) > 8:
        top = items[:7]
        others = sum(item["y_value"] for item in items[7:])
        if others > 0:
            top.append({"x_value": "Outros", "y_value": others})
        items = top
    else:
        items = items[:15]

    total_rows = valid_count + invalid_count
    invalid_ratio = round((invalid_count / total_rows) * 100) if total_rows else 0

    return {
        "config": dict(config),
        "data": items,
        "data_quality": {
            "valid_rows": valid_count,
            "invalid_rows": invalid_count,
            "invalid_ratio": invalid_ratio,
        },
    }


def get_available_filters(rows: list[dict], filters: list[Mapping[str, Any]]) -> list[dict]:
    available: list[dict] = []
    for filter_config in filters:
        column = _get(filter_config, "columnName", "column_name")
        if not column:
            continue
        values = {
            str(row.get(column)).strip()
            for row in rows
            if row.get(column) is not None and str(row.get(column)).strip() != ""
        }
        available.append(
            {
                "column_name": column,
                "label": _get(filter_config, "label", default=column),
                "options": sorted(values),
            }
        )
    return available


def apply_filters(
    rows: list[dict],
    filters: list[Mapping[str, Any]],
    params: Mapping[str, str],
) -> tuple[list[dict], dict[str, str]]:
    filtered_rows = rows
    active_filters: dict[str, str] = {}
    for filter_config in filters:
        column = _get(filter_config, "columnName", "column_name")
        if not column:
            continue
        value = params.get(column)
        if value and value != "all":
            active_filters[column] = value
            filtered_rows = [
                row for row in filtered_rows if str(row.get(column, "")).strip() == value
            ]
    return filtered_rows, active_filters


def build_plotly_figure(
    chart_type: str,
    data: list[dict],
    primary: str,
    secondary: str,
) -> dict:
    x_values = [item["x_value"] for item in data]
    y_values = [item["y_value"] for item in data]
    palette = [primary, secondary, *PALETTE]

    if chart_type == "pie":
        trace = go.Pie(
            labels=x_values,
            values=y_values,
            hole=0.42,
            marker=dict(colors=palette, line=dict(color="#ffffff", width=2)),
            textinfo="percent+label",
            textposition="inside",
            insidetextorientation="radial",
            hovertemplate="<b>%{label}</b><br>%{value:,.2f}<extra></extra>",
        )
    elif chart_type == "bar":
        trace = go.Bar(
            x=x_values,
            y=y_values,
            marker=dict(color=primary, line=dict(width=0)),
            hovertemplate="<b>%{x}</b><br>%{y:,.2f}<extra></extra>",
        )
    elif chart_type == "area":
        trace = go.Scatter(
            x=x_values,
            y=y_values,
            mode="lines",
            line=dict(color=primary, width=3, shape="spline"),
            fill="tozeroy",
            fillcolor="rgba(79, 70, 229, 0.16)",
            hovertemplate="<b>%{x}</b><br>%{y:,.2f}<extra></extra>",
        )
    elif chart_type == "scatter":
        trace = go.Scatter(
            x=x_values,
            y=y_values,
            mode="markers",
            marker=dict(color=primary, size=10, line=dict(color="#ffffff", width=1)),
            hovertemplate="<b>%{x}</b><br>%{y:,.2f}<extra></extra>",
        )
    else:
        trace = go.Scatter(
            x=x_values,
            y=y_values,
            mode="lines+markers",
            line=dict(color=primary, width=3, shape="spline"),
            marker=dict(color=primary, size=6, line=dict(color="#ffffff", width=1)),
            hovertemplate="<b>%{x}</b><br>%{y:,.2f}<extra></extra>",
        )

    xaxis_config = dict(
        showgrid=False,
        zeroline=False,
        tickfont=dict(size=11),
        automargin=True,
    )
    if chart_type in {"line", "area"} and x_values and all(
        re.match(r"^\d{4}-\d{2}-\d{2}", str(value)) for value in x_values
    ):
        xaxis_config["tickformat"] = "%d/%m"
        xaxis_config["nticks"] = 6
        xaxis_config["tickangle"] = 0
    elif chart_type == "bar":
        if len(x_values) > 8:
            xaxis_config["nticks"] = 8
        if any(len(str(value)) > 12 for value in x_values):
            xaxis_config["tickangle"] = -30

    layout = go.Layout(
        margin=dict(l=45, r=15, t=10, b=40),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", size=12, color="#475569"),
        xaxis=xaxis_config,
        yaxis=dict(gridcolor="#e2e8f0", zeroline=False, tickfont=dict(size=11), automargin=True),
        showlegend=chart_type == "pie",
        legend=dict(orientation="h", y=-0.15, font=dict(size=11)),
        hoverlabel=dict(bgcolor="#0f172a", font_color="#ffffff", bordercolor="#0f172a"),
        bargap=0.35,
    )
    figure = go.Figure(data=[trace], layout=layout)
    return json.loads(figure.to_json())


def build_dashboard_view(
    rows: list[dict],
    layout: Mapping[str, Any],
    params: Mapping[str, str],
    primary: str = "#4F46E5",
    secondary: str = "#06B6D4",
) -> dict:
    filters = layout.get("filters") or []
    available_filters = get_available_filters(rows, filters)
    filtered_rows, active_filters = apply_filters(rows, filters, params)

    kpis = [aggregate_kpi(filtered_rows, config) for config in (layout.get("kpis") or [])]
    charts: list[dict] = []
    for index, config in enumerate(layout.get("charts") or []):
        aggregated = aggregate_chart_data(filtered_rows, config)
        if not aggregated["data"]:
            continue
        chart_type = (_get(config, "type", default="bar") or "bar").lower()
        if chart_type == "pie" and any(
            item["y_value"] < 0 for item in aggregated["data"]
        ):
            # Plotly não representa proporções negativas corretamente.
            chart_type = "bar"
        chart_config = {**aggregated["config"], "type": chart_type}
        charts.append(
            {
                "id": f"chart-{index}",
                "config": chart_config,
                "data": aggregated["data"],
                "data_quality": aggregated["data_quality"],
                "figure": build_plotly_figure(
                    chart_type, aggregated["data"], primary, secondary
                ),
            }
        )

    return {
        "kpis": kpis,
        "charts": charts,
        "available_filters": available_filters,
        "active_filters": active_filters,
        "total_count": len(rows),
        "filtered_count": len(filtered_rows),
        "has_data": bool(rows),
    }
