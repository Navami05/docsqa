import pytest

from app.services.retry import call_with_retry, is_retryable


class FakeApiError(Exception):
    def __init__(self, code):
        super().__init__(f"error {code}")
        self.code = code


def _flaky(failures, code=429):
    state = {"calls": 0}

    def fn():
        state["calls"] += 1
        if state["calls"] <= failures:
            raise FakeApiError(code)
        return "ok"

    return fn, state


def test_success_needs_no_retry():
    fn, state = _flaky(0)
    assert call_with_retry(fn, sleep=lambda s: None) == "ok"
    assert state["calls"] == 1


def test_transient_error_is_retried_with_growing_delays():
    fn, state = _flaky(2)
    sleeps = []
    assert call_with_retry(fn, attempts=3, base_delay=1.0, sleep=sleeps.append) == "ok"
    assert state["calls"] == 3
    assert 1.0 <= sleeps[0] < 1.5
    assert 2.0 <= sleeps[1] < 2.5


def test_non_retryable_error_is_raised_immediately():
    fn, state = _flaky(5, code=400)
    with pytest.raises(FakeApiError):
        call_with_retry(fn, sleep=lambda s: None)
    assert state["calls"] == 1


def test_gives_up_after_the_last_attempt():
    fn, state = _flaky(10)
    with pytest.raises(FakeApiError):
        call_with_retry(fn, attempts=3, sleep=lambda s: None)
    assert state["calls"] == 3


def test_is_retryable_checks_status_code():
    assert is_retryable(FakeApiError(503))
    assert not is_retryable(FakeApiError(404))
    assert not is_retryable(RuntimeError("no code attribute"))


def test_busy_model_returns_503_and_saves_nothing(client, make_user, monkeypatch):
    def busy(question, sources, history):
        raise FakeApiError(429)

    monkeypatch.setattr("app.services.llm.generate_answer", busy)
    h = make_user()
    client.post(
        "/documents", headers=h,
        files={"file": ("wind.txt", b"Wind turbines convert the kinetic energy of wind into electricity. " * 40, "text/plain")},
    )
    conv = client.post("/conversations", headers=h, json={}).json()["id"]

    r = client.post(
        f"/conversations/{conv}/messages", headers=h,
        json={"content": "how do wind turbines make electricity"},
    )
    assert r.status_code == 503
    assert "busy" in r.json()["detail"]
    assert client.get(f"/conversations/{conv}", headers=h).json()["messages"] == []