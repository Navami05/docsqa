import httpx
import pytest

from frontend.api_client import ApiClient, ApiError, cited_numbers


def make_client(handler):
    return ApiClient(
        base_url="http://test", token="abc", transport=httpx.MockTransport(handler)
    )


def test_cited_numbers_collects_all_markers():
    assert cited_numbers("Fact [1]. More [2, 3] and again [1].") == {1, 2, 3}


def test_cited_numbers_ignores_non_numeric_brackets():
    assert cited_numbers("See [a] and [1a], no citations here") == set()


def test_sends_bearer_token():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json=[])

    make_client(handler).list_documents()
    assert seen["auth"] == "Bearer abc"


def test_error_detail_becomes_api_error():
    def handler(request):
        return httpx.Response(409, json={"detail": "Username already taken"})

    with pytest.raises(ApiError) as exc:
        make_client(handler).register("alice", "password123")
    assert exc.value.status == 409
    assert "already taken" in exc.value.message


def test_validation_errors_are_joined():
    def handler(request):
        return httpx.Response(
            422, json={"detail": [{"msg": "String too short"}, {"msg": "Bad pattern"}]}
        )

    with pytest.raises(ApiError) as exc:
        make_client(handler).register("a", "x")
    assert exc.value.message == "String too short; Bad pattern"


def test_unreachable_server_gives_friendly_error():
    def handler(request):
        raise httpx.ConnectError("boom")

    with pytest.raises(ApiError) as exc:
        make_client(handler).list_documents()
    assert exc.value.status == 0
    assert "Cannot reach" in exc.value.message


def test_204_returns_none():
    def handler(request):
        return httpx.Response(204)

    assert make_client(handler).delete_document(1) is None