def _register(client, username="alice", password="password123"):
    return client.post(
        "/auth/register", json={"username": username, "password": password}
    )


def _login(client, username="alice", password="password123"):
    return client.post("/auth/login", data={"username": username, "password": password})


def test_register_login_and_me(client):
    assert _register(client).status_code == 201
    token = _login(client).json()["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["username"] == "alice"


def test_duplicate_username_rejected(client):
    _register(client)
    assert _register(client).status_code == 409


def test_wrong_password_rejected(client):
    _register(client)
    assert _login(client, password="wrongpassword").status_code == 401


def test_me_requires_token(client):
    assert client.get("/auth/me").status_code == 401


def test_invalid_token_rejected(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


def test_password_is_not_stored_in_plain_text(client):
    from app.models import User
    from app.main import app
    from app.database import get_db

    _register(client)
    db = next(app.dependency_overrides[get_db]())
    user = db.query(User).filter_by(username="alice").one()
    assert user.password_hash != "password123"
    assert user.password_hash.startswith("$argon2")