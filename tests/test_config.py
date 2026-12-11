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
