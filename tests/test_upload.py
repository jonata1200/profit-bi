from conftest import csrf_from_html, register_user

from profit_bi.config import settings

CSV_CONTENT = """data,produto,valor
01/01/2026,Camiseta,100
02/01/2026,Calça,250
03/01/2026,Camiseta,150
04/01/2026,Bermuda,80
"""


def test_upload_preview_and_process(client):
    assert register_user(client).status_code == 303
    dashboard = client.get("/dashboard")
    csrf = csrf_from_html(dashboard.text)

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
    assert "vendas.csv" in preview.text
    assert "Prévia dos dados" in preview.text

    import re

    upload_id = re.search(r'name="upload_id" value="([^"]+)"', preview.text)
    assert upload_id
    csrf_process = csrf_from_html(preview.text)

    processed = client.post(
        "/dashboard/upload/process",
        data={
            "csrf_token": csrf_process,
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
    location = processed.headers["location"]
    assert location.startswith("/dashboard/bi/")

    bi_page = client.get(location)
    assert bi_page.status_code == 200
    assert "Total valor" in bi_page.text or "Total de Registros" in bi_page.text
    assert "chart-0" in bi_page.text
    assert "plotly-basic-2.35.2.min.js" in bi_page.text
    assert "IntersectionObserver" in bi_page.text
    assert "ResizeObserver" in bi_page.text
    assert "resizeProfitBICharts" in bi_page.text


def test_process_rejects_all_columns_ignored(client):
    assert register_user(client).status_code == 303
    csrf = csrf_from_html(client.get("/dashboard").text)
    preview = client.post(
        "/dashboard/upload",
        files={"file": ("vendas.csv", CSV_CONTENT.encode("utf-8"), "text/csv")},
        data={"csrf_token": csrf, "primary_color": "#4F46E5", "secondary_color": "#06B6D4"},
    )
    import re

    upload_id = re.search(r'name="upload_id" value="([^"]+)"', preview.text).group(1)
    response = client.post(
        "/dashboard/upload/process",
        data={
            "csrf_token": csrf_from_html(preview.text),
            "upload_id": upload_id,
            "primary_color": "#4F46E5",
            "secondary_color": "#06B6D4",
            "map_0": "ignore",
            "map_1": "ignore",
            "map_2": "ignore",
        },
    )
    assert response.status_code == 400
    assert "Selecione pelo menos uma coluna" in response.text


def test_upload_rejects_oversized_file_before_reading(client, monkeypatch):
    assert register_user(client).status_code == 303
    csrf = csrf_from_html(client.get("/dashboard").text)
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)

    oversized = b"a,b\n" + (b"x,y\n" * 300_000)  # ~1,2 MB
    response = client.post(
        "/dashboard/upload",
        files={"file": ("grande.csv", oversized, "text/csv")},
        data={"csrf_token": csrf},
    )
    assert response.status_code == 413
    assert "Arquivo muito grande" in response.text


def test_upload_rejects_invalid_extension(client):
    assert register_user(client).status_code == 303
    csrf = csrf_from_html(client.get("/dashboard").text)
    response = client.post(
        "/dashboard/upload",
        files={"file": ("dados.txt", b"a,b\n1,2\n", "text/plain")},
        data={"csrf_token": csrf},
    )
    assert response.status_code == 400
    assert "Formato não suportado" in response.text
