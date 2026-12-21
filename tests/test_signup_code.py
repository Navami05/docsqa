from app.config import settings


def _register(client, username="carol", password="password123", code=None):
    body = {"username": username, "password": password}
    if code is not None:
        body["invite_code"] = code
    return client.post("/auth/register", json=body)


def test_registration_is_open_when_no_code_is_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "signup_code", "")
    assert _register(client).status_code == 201


def test_registration_requires_the_invite_code(client, monkeypatch):
    monkeypatch.setattr(settings, "signup_code", "open-sesame")
    assert _register(client).status_code == 403
    assert _register(client, code="wrong").status_code == 403
    assert _register(client, code="open-sesame").status_code == 201


def test_login_does_not_need_the_invite_code(client, monkeypatch):
    monkeypatch.setattr(settings, "signup_code", "open-sesame")
    assert _register(client, code="open-sesame").status_code == 201
    r = client.post("/auth/login", data={"username": "carol", "password": "password123"})
    assert r.status_code == 200