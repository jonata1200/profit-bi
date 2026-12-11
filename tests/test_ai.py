from profit_bi.config import settings
from profit_bi.services.ai import _build_sample_preview, generate_smart_dashboard


def test_sample_preview_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "ai_include_sample_values", False)
    assert _build_sample_preview([{"produto": "Camiseta", "valor": 10}]) == []


def test_sample_preview_is_truncated(monkeypatch):
    monkeypatch.setattr(settings, "ai_include_sample_values", True)
    monkeypatch.setattr(settings, "ai_sample_rows", 1)
    preview = _build_sample_preview(
        [{"produto": "x" * 200}, {"produto": "ignorado"}]
    )
    assert len(preview) == 1
    assert len(preview[0]["produto"]) == 80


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
