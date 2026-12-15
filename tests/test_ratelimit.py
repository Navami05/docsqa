from app.config import settings
from app.ratelimit import RateLimiter


def test_blocks_after_limit_and_reports_retry_after():
    now = [0.0]
    rl = RateLimiter(clock=lambda: now[0])
    assert rl.check("k", 2, 60) is None
    assert rl.check("k", 2, 60) is None
    assert rl.check("k", 2, 60) == 60
    now[0] = 45
    assert rl.check("k", 2, 60) == 15


def test_allows_again_after_window():
    now = [0.0]
    rl = RateLimiter(clock=lambda: now[0])
    rl.check("k", 1, 10)
    assert rl.check("k", 1, 10) is not None
    now[0] = 10.0
    assert rl.check("k", 1, 10) is None


def test_keys_are_independent():
    rl = RateLimiter(clock=lambda: 0.0)
    assert rl.check("a", 1, 60) is None
    assert rl.check("a", 1, 60) is not None
    assert rl.check("b", 1, 60) is None


def test_login_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_limit", 3)
    attempt = {"username": "nobody", "password": "wrongpass1"}
    for _ in range(3):
        assert client.post("/auth/login", data=attempt).status_code == 401
    blocked = client.post("/auth/login", data=attempt)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1


def test_chat_is_rate_limited_per_user(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "chat_limit", 2)
    alice, bob = make_user("alice"), make_user("bob")
    conv = client.post("/conversations", headers=alice, json={}).json()["id"]
    url = f"/conversations/{conv}/messages"

    for _ in range(2):
        assert client.post(url, headers=alice, json={"content": "hello there"}).status_code == 200
    assert client.post(url, headers=alice, json={"content": "hello there"}).status_code == 429
    assert len(client.get(f"/conversations/{conv}", headers=alice).json()["messages"]) == 4

    bob_conv = client.post("/conversations", headers=bob, json={}).json()["id"]
    bob_url = f"/conversations/{bob_conv}/messages"
    assert client.post(bob_url, headers=bob, json={"content": "hello there"}).status_code == 200


def test_upload_is_rate_limited(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "upload_limit", 1)
    h = make_user()
    first = client.post(
        "/documents", headers=h,
        files={"file": ("a.txt", b"first file content. " * 50, "text/plain")},
    )
    assert first.status_code == 202
    second = client.post(
        "/documents", headers=h,
        files={"file": ("b.txt", b"second file content. " * 50, "text/plain")},
    )
    assert second.status_code == 429