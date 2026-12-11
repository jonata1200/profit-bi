from profit_bi.services.aggregation import build_dashboard_view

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
