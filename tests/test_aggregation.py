from profit_bi.services.aggregation import (
    aggregate_chart_data,
    aggregate_kpi,
    build_dashboard_view,
    build_plotly_figure,
)

ROWS = [
    {"data": "01/01/2026", "produto": "Camiseta", "valor": 100},
    {"data": "02/01/2026", "produto": "Calça", "valor": 250},
    {"data": "03/01/2026", "produto": "Camiseta", "valor": 150},
]

LAYOUT = {
    "kpis": [
        {
            "title": "Total valor",
            "metricColumn": "valor",
            "aggregation": "sum",
            "format": "currency",
        },
        {
            "title": "Registros",
            "metricColumn": "produto",
            "aggregation": "count",
            "format": "number",
        },
    ],
    "charts": [
        {
            "title": "Valor por produto",
            "type": "bar",
            "xAxisColumn": "produto",
            "yAxisColumn": "valor",
            "yAggregation": "sum",
        },
        {
            "title": "Evolução",
            "type": "line",
            "xAxisColumn": "data",
            "yAxisColumn": "valor",
            "yAggregation": "sum",
        },
    ],
    "filters": [{"column_name": "produto", "label": "Produto"}],
    "brandColors": {"primary": "#4F46E5", "secondary": "#06B6D4"},
}


def test_kpi_and_chart_aggregation():
    view = build_dashboard_view(ROWS, LAYOUT, {})
    assert view["kpis"][0]["numeric_value"] == 500
    assert view["kpis"][1]["numeric_value"] == 3
    assert len(view["charts"]) == 2
    assert view["charts"][0]["data"][0]["x_value"] == "Camiseta"
    assert view["charts"][0]["data"][0]["y_value"] == 250
    assert "data" in view["charts"][0]["figure"]


def test_filters_apply():
    view = build_dashboard_view(ROWS, LAYOUT, {"produto": "Camiseta"})
    assert view["filtered_count"] == 2
    assert view["kpis"][0]["numeric_value"] == 250
    assert view["active_filters"] == {"produto": "Camiseta"}
    assert {item["label"] for item in view["available_filters"]} == {"Produto"}


def test_pie_with_negative_values_falls_back_to_bar():
    rows = [
        {"produto": "A", "valor": -10},
        {"produto": "B", "valor": 20},
    ]
    layout = {
        "kpis": [],
        "charts": [
            {
                "title": "Proporção",
                "type": "pie",
                "xAxisColumn": "produto",
                "yAxisColumn": "valor",
                "yAggregation": "sum",
            }
        ],
        "filters": [],
    }
    view = build_dashboard_view(rows, layout, {})
    assert view["charts"][0]["config"]["type"] == "bar"
    assert any(trace.get("type") == "bar" for trace in view["charts"][0]["figure"]["data"])


def test_count_kpi_counts_non_null_values_by_default():
    rows = [{"produto": "A", "valor": None}, {"produto": "B", "valor": 10}]
    kpi = aggregate_kpi(
        rows,
        {
            "title": "Valores preenchidos",
            "metricColumn": "valor",
            "aggregation": "count",
            "format": "number",
        },
    )
    assert kpi["numeric_value"] == 1


def test_count_rows_kpi_counts_all_rows():
    rows = [{"produto": "A", "valor": None}, {"produto": "B", "valor": 10}]
    kpi = aggregate_kpi(
        rows,
        {
            "title": "Total de Registros",
            "metricColumn": "valor",
            "aggregation": "count",
            "format": "number",
            "countRows": True,
        },
    )
    assert kpi["numeric_value"] == 2


def test_dates_with_years_are_not_merged():
    rows = [
        {"data": "01/01/2025", "valor": 100},
        {"data": "01/01/2026", "valor": 200},
    ]
    result = aggregate_chart_data(
        rows,
        {"type": "bar", "xAxisColumn": "data", "yAxisColumn": "valor"},
    )
    assert len(result["data"]) == 2
    assert {item["x_value"] for item in result["data"]} == {"01/01/2025", "01/01/2026"}
    assert {item["y_value"] for item in result["data"]} == {100.0, 200.0}


def test_snake_case_layout_is_accepted():
    layout = {
        "kpis": [
            {
                "title": "Total",
                "metric_column": "valor",
                "aggregation": "sum",
                "format": "number",
            }
        ],
        "charts": [
            {
                "title": "Por produto",
                "type": "bar",
                "x_axis_column": "produto",
                "y_axis_column": "valor",
            }
        ],
        "filters": [],
    }
    view = build_dashboard_view(ROWS, layout, {})
    assert view["kpis"][0]["numeric_value"] == 500
    assert view["charts"][0]["data"]


def test_date_axis_limits_tick_count():
    data = [
        {"x_value": f"2026-01-{day:02d}", "y_value": day * 10}
        for day in range(1, 31)
    ]
    figure = build_plotly_figure("line", data, "#4F46E5", "#06B6D4")
    xaxis = figure["layout"]["xaxis"]
    assert xaxis["nticks"] == 6
    assert "dtick" not in xaxis
    assert xaxis["tickformat"] == "%d/%m"


def test_bar_axis_limits_tick_count_for_many_categories():
    data = [
        {"x_value": f"Produto {index}", "y_value": index * 10}
        for index in range(1, 16)
    ]
    figure = build_plotly_figure("bar", data, "#4F46E5", "#06B6D4")
    assert figure["layout"]["xaxis"]["nticks"] == 8
