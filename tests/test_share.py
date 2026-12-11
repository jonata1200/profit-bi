import uuid
from urllib.parse import parse_qs, urlparse

from conftest import create_dashboard, csrf_from_html, register_user
from sqlalchemy import select

from profit_bi.database import SessionLocal
from profit_bi.models import Dashboard


def test_share_password_flow_and_unshare(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)

    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "senha123", "expires_at": ""},
        follow_redirects=False,
    )
    assert shared.status_code == 303
    query = parse_qs(urlparse(shared.headers["location"]).query)
    share_url = query["share_url"][0]
    token = share_url.rsplit("/", 1)[-1]
    owner_cookie = client.cookies.get("profitbi_session")

    client.cookies.clear()
    gate = client.get(f"/share/{token}")
    assert gate.status_code == 200
    assert "Este painel é protegido" in gate.text

    wrong = client.post(
        f"/share/{token}/unlock",
        data={"password": "senha-errada"},
        follow_redirects=False,
    )
    assert wrong.status_code == 400
    assert "Senha incorreta" in wrong.text

    unlocked = client.post(
        f"/share/{token}/unlock",
        data={"password": "senha123"},
        follow_redirects=False,
    )
    assert unlocked.status_code == 303

    public_view = client.get(f"/share/{token}")
    assert public_view.status_code == 200
    assert "vendas" in public_view.text.lower()
    assert "chart-0" in public_view.text

    client.cookies.clear()
    client.cookies.set("profitbi_session", owner_cookie)
    owner_csrf = csrf_from_html(client.get(location).text)
    unshare = client.post(
        f"/dashboard/bi/{dataset_id}/unshare",
        data={"csrf_token": owner_csrf},
        follow_redirects=False,
    )
    assert unshare.status_code == 303


def test_share_cookie_invalidated_after_password_change(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)

    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "senha-A", "expires_at": ""},
        follow_redirects=False,
    )
    assert shared.status_code == 303
    token = parse_qs(urlparse(shared.headers["location"]).query)["share_url"][0].rsplit("/", 1)[-1]
    owner_session = client.cookies.get("profitbi_session")

    client.cookies.clear()
    assert client.get(f"/share/{token}").status_code == 200
    assert client.post(
        f"/share/{token}/unlock",
        data={"password": "senha-A"},
        follow_redirects=False,
    ).status_code == 303
    old_share_cookie = client.cookies.get(f"profitbi_share_{token}")
    assert old_share_cookie

    client.cookies.clear()
    client.cookies.set("profitbi_session", owner_session)
    csrf = csrf_from_html(client.get(location).text)
    assert client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "senha-B", "expires_at": ""},
        follow_redirects=False,
    ).status_code == 303

    client.cookies.clear()
    client.cookies.set(f"profitbi_share_{token}", old_share_cookie)
    response = client.get(f"/share/{token}")
    assert response.status_code == 200
    assert "Este painel é protegido" in response.text
    assert "vendas" not in response.text.lower()


def test_share_view_count_increments_atomically(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)
    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "", "expires_at": ""},
        follow_redirects=False,
    )
    token = parse_qs(urlparse(shared.headers["location"]).query)["share_url"][0].rsplit("/", 1)[-1]
    client.cookies.clear()

    assert client.get(f"/share/{token}").status_code == 200
    assert client.get(f"/share/{token}").status_code == 200

    db = SessionLocal()
    try:
        dashboard = db.scalar(
            select(Dashboard).where(Dashboard.dataset_id == uuid.UUID(dataset_id))
        )
        assert dashboard.share_view_count == 2
    finally:
        db.close()


def test_share_pages_have_noindex_and_no_store_headers(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)
    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "", "expires_at": ""},
        follow_redirects=False,
    )
    token = parse_qs(urlparse(shared.headers["location"]).query)["share_url"][0].rsplit("/", 1)[-1]
    client.cookies.clear()

    response = client.get(f"/share/{token}")
    assert response.status_code == 200
    assert response.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert 'name="robots" content="noindex,nofollow"' in response.text


def test_share_without_password_is_public(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)
    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "", "expires_at": ""},
        follow_redirects=False,
    )
    assert shared.status_code == 303
    token = parse_qs(urlparse(shared.headers["location"]).query)["share_url"][0].rsplit("/", 1)[-1]
    client.cookies.clear()
    response = client.get(f"/share/{token}")
    assert response.status_code == 200
    assert "vendas" in response.text.lower()


def test_share_expired_link_returns_410(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    csrf = csrf_from_html(client.get(location).text)
    shared = client.post(
        f"/dashboard/bi/{dataset_id}/share",
        data={"csrf_token": csrf, "password": "", "expires_at": "2020-01-01"},
        follow_redirects=False,
    )
    assert shared.status_code == 303
    token = parse_qs(urlparse(shared.headers["location"]).query)["share_url"][0].rsplit("/", 1)[-1]
    client.cookies.clear()
    response = client.get(f"/share/{token}")
    assert response.status_code == 410
    assert "Link expirado" in response.text
