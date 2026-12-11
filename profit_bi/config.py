from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, AnyHttpUrl, Field, TypeAdapter, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_http_url = TypeAdapter(AnyHttpUrl)


class Settings(BaseSettings):
    """Configuração tipada da aplicação.

    Aceita os nomes novos (SECRET_KEY, BASE_URL) e também os nomes da versão
    Next.js (BETTER_AUTH_SECRET, NEXT_PUBLIC_BASE_URL) para facilitar a migração.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Profit BI"
    environment: str = "development"

    secret_key: str = Field(
        min_length=32,
        validation_alias=AliasChoices("SECRET_KEY", "BETTER_AUTH_SECRET"),
    )
    database_url: str = Field(
        default="postgresql+psycopg://profitbi:profitbi@localhost:5432/profitbi",
        validation_alias=AliasChoices("DATABASE_URL"),
    )
    base_url: str = Field(
        default="http://localhost:8000",
        validation_alias=AliasChoices("BASE_URL", "NEXT_PUBLIC_BASE_URL", "BETTER_AUTH_URL"),
    )

    # Sessão
    session_cookie_name: str = "profitbi_session"
    session_max_age_seconds: int = 60 * 60 * 24 * 30
    share_cookie_max_age_seconds: int = 60 * 60 * 24
    max_password_length: int = 256

    # Limites
    max_upload_size_mb: int = 10
    max_rows: int = 50_000
    max_dashboard_rows: int = 20_000
    upload_temp_ttl_hours: int = 24
    number_locale: Literal["pt-BR", "en-US"] = "pt-BR"
    dashboard_page_size: int = 12
    view_cache_ttl_seconds: int = 60
    auto_create_tables: bool = False

    # Rate limiting distribuído (opcional; sem Redis usa memória local)
    redis_url: str | None = None

    # Só confie em X-Forwarded-For quando houver um proxy reverso confiável.
    trust_proxy_headers: bool = False
    trusted_proxy_count: int = Field(default=1, ge=1)

    # IA — OpenCode Go (padrão) ou Ollama (opcional)
    ai_provider: Literal["opencode", "ollama"] = "opencode"
    opencode_api_key: str | None = None
    opencode_model: str = "deepseek-v4.1-flash"
    opencode_base_url: str = "https://opencode.ai/inference/go/openai/v1"
    ollama_api_key: str | None = None
    ollama_model: str = "gemma4:31b-cloud"
    ollama_base_url: str = "https://ollama.com/v1"
    ai_request_timeout_seconds: int = 120
    ai_max_retries: int = 1
    ai_generation_timeout_seconds: int = 300
    ai_sample_rows: int = 8
    ai_include_sample_values: bool = True

    # Google OAuth (pré-configurado para a próxima fase)
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str | None = None
    google_analytics_redirect_uri: str | None = None

    # Meta Ads (próxima fase)
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    meta_redirect_uri: str | None = None

    @field_validator("base_url", mode="before")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        normalized = _http_url.validate_python(str(value).strip())
        return str(normalized).rstrip("/")

    @field_validator("opencode_base_url", "ollama_base_url", mode="before")
    @classmethod
    def _validate_ai_base_url(cls, value: str) -> str:
        normalized = _http_url.validate_python(str(value).strip())
        return str(normalized).rstrip("/")

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        value = value.strip()
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @property
    def ai_api_key(self) -> str | None:
        if self.ai_provider == "opencode":
            return self.opencode_api_key
        return self.ollama_api_key

    @property
    def ai_base_url(self) -> str:
        if self.ai_provider == "opencode":
            return self.opencode_base_url
        return self.ollama_base_url

    @property
    def ai_model(self) -> str:
        if self.ai_provider == "opencode":
            return self.opencode_model
        return self.ollama_model

    @property
    def ai_configured(self) -> bool:
        return bool(self.ai_api_key and self.ai_api_key != "dummy")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
