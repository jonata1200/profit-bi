import pytest
from pydantic import ValidationError

from profit_bi.config import Settings


def make_settings(**overrides) -> Settings:
    values = {
        "secret_key": "x" * 32,
        "database_url": "sqlite://",
        "base_url": "http://localhost:8000",
    }
    values.update(overrides)
    return Settings(**values)


def test_base_url_rejects_invalid_value():
    with pytest.raises(ValidationError):
        make_settings(base_url="isso-nao-e-uma-url")


def test_base_url_normalizes_trailing_slash():
    settings = make_settings(base_url="https://profit-bi.example.com/")
    assert settings.base_url == "https://profit-bi.example.com"


def test_default_ai_provider_is_opencode_go():
    settings = make_settings()
    assert settings.ai_provider == "opencode"
    assert settings.ai_base_url == "https://opencode.ai/inference/go/openai/v1"
    assert settings.ai_model == "deepseek-v4.1-flash"
    assert settings.ai_configured is False


def test_opencode_key_enables_ai():
    settings = make_settings(opencode_api_key="oc_sk_test")
    assert settings.ai_configured is True
    assert settings.ai_api_key == "oc_sk_test"


def test_ollama_provider_can_be_selected():
    settings = make_settings(
        ai_provider="ollama",
        ollama_api_key="ollama-test-key",
    )
    assert settings.ai_configured is True
    assert settings.ai_base_url == "https://ollama.com/v1"
    assert settings.ai_model == "gemma4:31b-cloud"
