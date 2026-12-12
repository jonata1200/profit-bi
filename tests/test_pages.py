from conftest import csrf_from_html, register_user
from sqlalchemy import select

from profit_bi.config import settings
from profit_bi.database import SessionLocal
from profit_bi.models import Dataset, Workspace


def test_public_pages_render(client):
    landing = client.get("/")
    assert landing.status_code == 200
    assert "Content-Security-Policy" in landing.headers
    assert "frame-ancestors 'none'" in landing.headers["Content-Security-Policy"]
    assert "connect-src 'self' https://cdn.jsdelivr.net https://unpkg.com https://cdn.plot.ly" in landing.headers["Content-Security-Policy"]
    assert landing.headers["X-Content-Type-Options"] == "nosniff"
    assert 'integrity="sha384-' in landing.text
    assert "alpinejs@3.14.1" in landing.text
    assert 'aria-label="Abrir menu"' in landing.text
    assert "mobileOpen" in landing.text
    assert "/static/css/tailwind.css" in landing.text
    assert "@tailwindcss/browser" not in landing.text
    assert "htmx.org@2.0.4" not in landing.text
    assert "profitbi-theme" in landing.text
    assert "data-theme-toggle" in landing.text
    assert "theme-icon-sun" in landing.text
    assert "theme-icon-moon" in landing.text
    assert client.get("/static/css/tailwind.css").status_code == 200
    app_js = client.get("/static/js/app.js")
    assert app_js.status_code == 200
    assert "window.toggleTheme" in app_js.text
    app_css = client.get("/static/css/app.css")
    assert app_css.status_code == 200
    assert "html.dark body" in app_css.text
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/terms").status_code == 200
    assert client.get("/privacy").status_code == 200
    assert client.get("/healthz").json()["status"] == "ok"
    missing = client.get("/pagina-inexistente")
    assert missing.status_code == 404
    assert "Página não encontrada" in missing.text


def test_theme_toggle_on_public_pages(client):
    for path in ["/", "/login", "/register", "/terms", "/privacy", "/pagina-inexistente"]:
        response = client.get(path)
        assert response.status_code in {200, 404}
        assert "data-theme-toggle" in response.text


def test_hsts_only_in_production(client, monkeypatch):
    assert "Strict-Transport-Security" not in client.get("/").headers
    monkeypatch.setattr(settings, "environment", "production")
    response = client.get("/")
    assert "Strict-Transport-Security" in response.headers


def test_dashboard_has_collapsible_sidebar(client):
    assert register_user(client).status_code == 303
    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "dashboard-sidebar" in page.text
    assert "dashboard-main" in page.text
    assert "getSidebarCollapsed()" in page.text
    assert "sidebar-toggle" in page.text
    assert "sidebar-label" in page.text
    assert "htmx.org@2.0.4" in page.text
    assert "data-theme-toggle" in page.text


def test_dashboard_pagination(client, monkeypatch):
    assert register_user(client).status_code == 303
    db = SessionLocal()
    try:
        workspace = db.scalar(select(Workspace))
        for index in range(3):
            db.add(
                Dataset(
                    workspace_id=workspace.id,
                    name=f"Dataset {index}",
                    status="ready",
                    row_count=1,
                )
            )
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(settings, "dashboard_page_size", 1)
    page_one = client.get("/dashboard?page=1")
    page_two = client.get("/dashboard?page=2")
    assert "Página 1 de 3" in page_one.text
    assert "Página 2 de 3" in page_two.text


def test_settings_rejects_invalid_birth_date(client):
    assert register_user(client).status_code == 303
    settings_page = client.get("/dashboard/settings")
    csrf = csrf_from_html(settings_page.text)
    response = client.post(
        "/dashboard/settings",
        data={
            "csrf_token": csrf,
            "name": "Usuário Teste",
            "phone": "",
            "date_of_birth": "2020-13-40",
            "gender": "",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "error=" in response.headers["location"]
    assert "Data+de+nascimento+inv" in response.headers["location"]


def test_settings_page_and_update(client):
    assert register_user(client).status_code == 303
    settings = client.get("/dashboard/settings")
    assert settings.status_code == 200
    csrf = csrf_from_html(settings.text)

    updated = client.post(
        "/dashboard/settings",
        data={
            "csrf_token": csrf,
            "name": "Nome Atualizado",
            "phone": "(11) 99999-9999",
            "date_of_birth": "1990-05-10",
            "gender": "outro",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303
    page = client.get("/dashboard/settings")
    assert "Nome Atualizado" in page.text
    assert "(11) 99999-9999" in page.text
