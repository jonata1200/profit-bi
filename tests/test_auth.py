from conftest import csrf_from_html, preauth_csrf_from_html, register_user


def test_register_login_and_logout(client):
    response = register_user(client)
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "Usuário Teste" in dashboard.text

    csrf = csrf_from_html(dashboard.text)
    logout = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=False)
    assert logout.status_code == 303
    assert logout.headers["location"].startswith("/login")

    assert client.get("/dashboard", follow_redirects=False).status_code == 303

    login_page = client.get("/login")
    login = client.post(
        "/login",
        data={
            "email": "teste@example.com",
            "password": "senha-segura-123",
            "csrf_token": preauth_csrf_from_html(login_page.text),
        },
        follow_redirects=False,
    )
    assert login.status_code == 303
    assert login.headers["location"] == "/dashboard"


def test_register_rejects_duplicate_email(client):
    assert register_user(client).status_code == 303
    client.cookies.clear()
    duplicate = register_user(client, email="teste@example.com")
    assert duplicate.status_code == 400
    assert "Já existe uma conta" in duplicate.text


def test_login_rejects_invalid_preauth_csrf(client):
    client.get("/login")
    response = client.post(
        "/login",
        data={
            "email": "teste@example.com",
            "password": "senha-segura-123",
            "csrf_token": "token-invalido",
        },
        follow_redirects=False,
    )
    assert response.status_code == 403
    assert "Sessão expirada" in response.text


def test_register_rejects_password_above_limit(client):
    response = register_user(client, password="x" * 257)
    assert response.status_code == 400
    assert "no máximo 256 caracteres" in response.text


def test_required_authentication_redirects(client):
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
