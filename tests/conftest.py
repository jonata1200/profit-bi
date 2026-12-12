import os
import re
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_profitbi.db")
os.environ.setdefault("AUTO_CREATE_TABLES", "false")
os.environ.setdefault("ENVIRONMENT", "test")
# Nunca faça chamadas reais à IA durante os testes; use o fallback.
os.environ["OPENCODE_API_KEY"] = "dummy"

import pytest
from fastapi.testclient import TestClient

from profit_bi.database import Base, engine
from profit_bi.main import app
from profit_bi.services.rate_limit import reset_rate_limits
from profit_bi.services.view_cache import clear_view_cache


@pytest.fixture(scope="session", autouse=True)
def cleanup_database_file():
    yield
    engine.dispose()
    if engine.url.drivername.startswith("sqlite"):
        Path("test_profitbi.db").unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def clean_database():
    reset_rate_limits()
    clear_view_cache()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def preauth_csrf_from_html(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "CSRF pré-autenticação não encontrado na página"
    return match.group(1)


def register_user(
    client: TestClient,
    name: str = "Usuário Teste",
    email: str = "teste@example.com",
    password: str = "senha-segura-123",
):
    page = client.get("/register")
    return client.post(
        "/register",
        data={
            "name": name,
            "email": email,
            "password": password,
            "password_confirm": password,
            "csrf_token": preauth_csrf_from_html(page.text),
        },
        follow_redirects=False,
    )


def csrf_from_html(html: str) -> str:
    match = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
    assert match, "CSRF token não encontrado na página"
    return match.group(1)


CSV_CONTENT = """data,produto,valor
01/01/2026,Camiseta,100
02/01/2026,Calça,250
03/01/2026,Camiseta,150
04/01/2026,Bermuda,80
"""


def create_dashboard(client: TestClient) -> str:
    csrf = csrf_from_html(client.get("/dashboard").text)
    preview = client.post(
        "/dashboard/upload",
        files={"file": ("vendas.csv", CSV_CONTENT.encode("utf-8"), "text/csv")},
        data={
            "csrf_token": csrf,
            "primary_color": "#4F46E5",
            "secondary_color": "#06B6D4",
        },
    )
    assert preview.status_code == 200
    upload_id = re.search(r'name="upload_id" value="([^"]+)"', preview.text)
    assert upload_id
    processed = client.post(
        "/dashboard/upload/process",
        data={
            "csrf_token": csrf_from_html(preview.text),
            "upload_id": upload_id.group(1),
            "primary_color": "#4F46E5",
            "secondary_color": "#06B6D4",
            "map_0": "date",
            "map_1": "category",
            "map_2": "number",
        },
        follow_redirects=False,
    )
    assert processed.status_code == 303
    return processed.headers["location"]
