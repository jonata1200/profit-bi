import uuid
from datetime import UTC, datetime, timedelta

from conftest import create_dashboard, csrf_from_html, register_user
from sqlalchemy import select

from profit_bi.database import SessionLocal
from profit_bi.models import Dashboard, Dataset, DatasetRow, Workspace


def test_pending_and_error_states_render(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]

    db = SessionLocal()
    try:
        dashboard = db.scalar(
            select(Dashboard).where(Dashboard.dataset_id == uuid.UUID(dataset_id))
        )
        dashboard.status = "pending"
        db.commit()
        dashboard_id = dashboard.id
    finally:
        db.close()

    pending = client.get(location)
    assert pending.status_code == 200
    assert "A IA está analisando seus dados" in pending.text
    assert "htmx.org@2.0.4" in pending.text

    status = client.get(f"/dashboard/bi/{dataset_id}/status")
    assert status.status_code == 200
    assert "Gerando layout executivo" in status.text

    db = SessionLocal()
    try:
        dashboard = db.get(Dashboard, dashboard_id)
        dashboard.status = "error"
        dashboard.error_log = "Falha simulada para teste."
        db.commit()
    finally:
        db.close()

    error_page = client.get(location)
    assert error_page.status_code == 200
    assert "Não foi possível gerar o dashboard" in error_page.text
    assert "Falha simulada para teste." in error_page.text


def test_dataset_without_dashboard_triggers_generation(client):
    assert register_user(client).status_code == 303
    db = SessionLocal()
    try:
        workspace = db.scalar(select(Workspace))
        dataset = Dataset(
            workspace_id=workspace.id,
            name="dataset legado",
            status="ready",
            row_count=1,
        )
        db.add(dataset)
        db.flush()
        db.add(
            DatasetRow(
                dataset_id=dataset.id,
                row_data={"data": "2026-01-01", "produto": "A", "valor": 10},
            )
        )
        db.commit()
        dataset_id = str(dataset.id)
    finally:
        db.close()

    page = client.get(f"/dashboard/bi/{dataset_id}")
    assert page.status_code == 200

    db = SessionLocal()
    try:
        dashboard = db.scalar(
            select(Dashboard).where(Dashboard.dataset_id == uuid.UUID(dataset_id))
        )
        assert dashboard is not None
        print("STATUS APOS GERACAO AUTOMATICA:", dashboard.status)
        assert dashboard.status == "ready"
        assert dashboard.layout_config.get("kpis")
    finally:
        db.close()


def test_stale_processing_is_recovered(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]

    db = SessionLocal()
    try:
        dashboard = db.scalar(
            select(Dashboard).where(Dashboard.dataset_id == uuid.UUID(dataset_id))
        )
        dashboard.status = "processing"
        dashboard.updated_at = datetime.now(UTC) - timedelta(hours=2)
        db.commit()
        dashboard_id = dashboard.id
    finally:
        db.close()

    page = client.get(location)
    assert page.status_code == 200
    assert "Não foi possível gerar o dashboard" in page.text
    assert "expirou" in page.text.lower()

    db = SessionLocal()
    try:
        dashboard = db.get(Dashboard, dashboard_id)
        assert dashboard.status == "error"
    finally:
        db.close()


def test_generate_is_blocked_while_processing(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]

    db = SessionLocal()
    try:
        dashboard = db.scalar(
            select(Dashboard).where(Dashboard.dataset_id == uuid.UUID(dataset_id))
        )
        dashboard.status = "processing"
        dashboard.updated_at = datetime.now(UTC)
        db.commit()
        dashboard_id = dashboard.id
    finally:
        db.close()

    page = client.get(location)
    csrf = csrf_from_html(page.text)
    response = client.post(
        f"/dashboard/bi/{dataset_id}/generate",
        data={"csrf_token": csrf},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "error=" in response.headers["location"]

    db = SessionLocal()
    try:
        dashboard = db.get(Dashboard, dashboard_id)
        assert dashboard.status == "processing"
    finally:
        db.close()


def test_ready_status_returns_htmx_redirect(client):
    assert register_user(client).status_code == 303
    location = create_dashboard(client)
    dataset_id = location.rsplit("/", 1)[-1]
    response = client.get(f"/dashboard/bi/{dataset_id}/status")
    assert response.status_code == 200
    assert response.headers.get("HX-Redirect") == location
