WIND = b"Wind turbines convert the kinetic energy of wind into electricity. " * 40
COOKING = b"Pasta is cooked in boiling salted water until it is tender. " * 40


def _upload(client, headers, name, content):
    r = client.post(
        "/documents", headers=headers, files={"file": (name, content, "text/plain")}
    )
    assert r.status_code == 202
    return r.json()["id"]


def test_search_requires_auth(client):
    assert client.get("/search", params={"q": "wind"}).status_code == 401


def test_search_finds_the_relevant_document(client, make_user):
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    _upload(client, h, "cooking.txt", COOKING)

    hits = client.get(
        "/search", headers=h, params={"q": "how do wind turbines make electricity"}
    ).json()
    assert hits
    assert hits[0]["filename"] == "wind.txt"
    assert hits[0]["score"] > 0.3


def test_document_filter_restricts_results(client, make_user):
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    cooking_id = _upload(client, h, "cooking.txt", COOKING)

    hits = client.get(
        "/search", headers=h, params={"q": "wind turbines", "document_id": cooking_id}
    ).json()
    assert hits
    assert {hit["filename"] for hit in hits} == {"cooking.txt"}


def test_users_cannot_search_each_others_documents(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    _upload(client, alice, "wind.txt", WIND)

    hits = client.get("/search", headers=bob, params={"q": "wind turbines"}).json()
    assert hits == []


def test_searching_with_someone_elses_document_id_is_404(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    doc_id = _upload(client, alice, "wind.txt", WIND)

    r = client.get(
        "/search", headers=bob, params={"q": "wind turbines", "document_id": doc_id}
    )
    assert r.status_code == 404


def test_deleting_a_document_removes_its_vectors(client, make_user):
    h = make_user()
    doc_id = _upload(client, h, "wind.txt", WIND)
    assert client.get("/search", headers=h, params={"q": "wind turbines"}).json()

    client.delete(f"/documents/{doc_id}", headers=h)
    assert client.get("/search", headers=h, params={"q": "wind turbines"}).json() == []


def test_query_too_short_is_rejected(client, make_user):
    r = client.get("/search", headers=make_user(), params={"q": "a"})
    assert r.status_code == 422