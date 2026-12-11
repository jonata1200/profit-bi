from conftest import csrf_from_html, register_user


def test_public_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/terms").status_code == 200
    assert client.get("/privacy").status_code == 200
    assert client.get("/healthz").json()["status"] == "ok"
    missing = client.get("/pagina-inexistente")
    assert missing.status_code == 404
    assert "Página não encontrada" in missing.text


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
