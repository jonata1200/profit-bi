from profit_bi.services.ai import generate_smart_dashboard


def test_smart_fallback_generates_kpis_charts_and_filters():
    columns = ["data", "produto", "valor", "quantidade"]
    analysis = [
        {"name": "data", "type": "date"},
        {"name": "produto", "type": "category"},
        {"name": "valor", "type": "number"},
        {"name": "quantidade", "type": "number"},
    ]
    sample = [
        {
            "data": "2026-01-01",
            "produto": "Camiseta",
            "valor": 100,
            "quantidade": 2,
        }
    ]

    layout = generate_smart_dashboard(columns, analysis, sample, [])
    payload = layout.model_dump(by_alias=True)

    assert payload["kpis"]
    assert payload["charts"]
    assert payload["filters"]
    assert any(chart["type"] == "pie" for chart in payload["charts"])
    assert all(kpi["metricColumn"] in columns for kpi in payload["kpis"])
    assert all(filter["columnName"] != "Aba_Origem" for filter in payload["filters"])
