import json
from types import SimpleNamespace

from profit_bi.config import settings
from profit_bi.services import ai


def test_generate_ai_layout_uses_opencode_go(monkeypatch):
    layout = {
        "business_type": "teste",
        "kpis": [
            {
                "title": "Total valor",
                "metric_column": "valor",
                "aggregation": "sum",
                "format": "currency",
                "count_rows": False,
            }
        ],
        "charts": [
            {
                "title": "Valor por produto",
                "type": "bar",
                "xAxisColumn": "produto",
                "yAxisColumn": "valor",
                "yAggregation": "sum",
            }
        ],
        "filters": [{"column_name": "produto", "label": "Produto", "type": "select"}],
    }
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["create"] = kwargs
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=json.dumps(layout))
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["client"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(ai, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(settings, "ai_provider", "opencode")
    monkeypatch.setattr(settings, "opencode_api_key", "oc_sk_test")
    monkeypatch.setattr(
        settings,
        "opencode_base_url",
        "https://opencode.ai/inference/go/openai/v1",
    )
    monkeypatch.setattr(settings, "opencode_model", "deepseek-v4.1-flash")

    result = ai.generate_ai_layout(
        ["produto", "valor"],
        [
            {"name": "produto", "type": "category"},
            {"name": "valor", "type": "number"},
        ],
        [{"produto": "A", "valor": 10}],
        [],
        session_id="profit-bi-dashboard-123",
    )

    assert result is not None
    assert captured["client"]["api_key"] == "oc_sk_test"
    assert captured["client"]["base_url"] == "https://opencode.ai/inference/go/openai/v1"
    assert captured["client"]["default_headers"]["User-Agent"] == "profit-bi/0.2.0"
    assert captured["create"]["model"] == "deepseek-v4.1-flash"
    assert (
        captured["create"]["extra_headers"]["x-opencode-session"]
        == "profit-bi-dashboard-123"
    )
