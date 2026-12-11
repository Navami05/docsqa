from app.services.llm import build_prompt

WIND = b"Wind turbines convert the kinetic energy of wind into electricity. " * 40
COOKING = b"Pasta is cooked in boiling salted water until it is tender. " * 40
QUESTION = "how do wind turbines make electricity"


def _upload(client, headers, name, content):
    r = client.post(
        "/documents", headers=headers, files={"file": (name, content, "text/plain")}
    )
    assert r.status_code == 202
    return r.json()["id"]


def _new_chat(client, headers, document_id=None):
    r = client.post("/conversations", headers=headers, json={"document_id": document_id})
    assert r.status_code == 201
    return r.json()["id"]


def _ask(client, headers, conv_id, text=QUESTION):
    return client.post(
        f"/conversations/{conv_id}/messages", headers=headers, json={"content": text}
    )


def test_conversations_require_auth(client):
    assert client.get("/conversations").status_code == 401
    assert client.post("/conversations", json={}).status_code == 401


def test_create_list_and_get_conversation(client, make_user):
    h = make_user()
    conv_id = _new_chat(client, h)
    listed = client.get("/conversations", headers=h).json()
    assert [c["id"] for c in listed] == [conv_id]
    detail = client.get(f"/conversations/{conv_id}", headers=h).json()
    assert detail["title"] == "New chat"
    assert detail["messages"] == []


def test_users_cannot_access_each_others_conversations(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    conv_id = _new_chat(client, alice)

    assert client.get("/conversations", headers=bob).json() == []
    assert client.get(f"/conversations/{conv_id}", headers=bob).status_code == 404
    assert _ask(client, bob, conv_id).status_code == 404
    assert client.delete(f"/conversations/{conv_id}", headers=bob).status_code == 404
    assert client.get(f"/conversations/{conv_id}", headers=alice).status_code == 200


def test_cannot_attach_someone_elses_document(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    doc_id = _upload(client, alice, "wind.txt", WIND)
    r = client.post("/conversations", headers=bob, json={"document_id": doc_id})
    assert r.status_code == 404


def test_message_gets_answer_with_sources_and_is_saved(client, make_user):
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    conv_id = _new_chat(client, h)

    r = _ask(client, h, conv_id)
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "assistant"
    assert body["content"] == "Answer from sources [1]."
    assert body["sources"][0]["n"] == 1
    assert body["sources"][0]["filename"] == "wind.txt"

    detail = client.get(f"/conversations/{conv_id}", headers=h).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][0]["content"] == QUESTION
    assert detail["messages"][1]["sources"][0]["filename"] == "wind.txt"
    assert detail["title"] == QUESTION[:60]


def test_no_relevant_sources_skips_llm(client, make_user, monkeypatch):
    calls = []

    def spy(question, sources, history):
        calls.append(question)
        return "should not be used"

    monkeypatch.setattr("app.services.llm.generate_answer", spy)
    h = make_user()  # this user has no documents
    conv_id = _new_chat(client, h)

    body = _ask(client, h, conv_id).json()
    assert body["content"] == "I couldn't find that in your documents."
    assert body["sources"] == []
    assert calls == []


def test_llm_failure_returns_502_and_saves_nothing(client, make_user, monkeypatch):
    def boom(question, sources, history):
        raise RuntimeError("model down")

    monkeypatch.setattr("app.services.llm.generate_answer", boom)
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    conv_id = _new_chat(client, h)

    assert _ask(client, h, conv_id).status_code == 502
    assert client.get(f"/conversations/{conv_id}", headers=h).json()["messages"] == []


def test_document_scoped_conversation_only_uses_that_document(client, make_user):
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    cooking_id = _upload(client, h, "cooking.txt", COOKING)
    conv_id = _new_chat(client, h, document_id=cooking_id)

    body = _ask(client, h, conv_id, "how is pasta cooked in boiling water").json()
    assert body["sources"]
    assert {s["filename"] for s in body["sources"]} == {"cooking.txt"}


def test_history_is_sent_to_llm(client, make_user, monkeypatch):
    seen = []

    def fake(question, sources, history):
        seen.append(history)
        return f"answer {len(seen)}"

    monkeypatch.setattr("app.services.llm.generate_answer", fake)
    h = make_user()
    _upload(client, h, "wind.txt", WIND)
    conv_id = _new_chat(client, h)

    _ask(client, h, conv_id, "how do wind turbines make electricity")
    _ask(client, h, conv_id, "what do wind turbines convert into electricity")

    assert seen[0] == []
    assert seen[1] == [
        ("user", "how do wind turbines make electricity"),
        ("assistant", "answer 1"),
    ]


def test_deleting_document_keeps_chat_history(client, make_user):
    h = make_user()
    doc_id = _upload(client, h, "wind.txt", WIND)
    conv_id = _new_chat(client, h, document_id=doc_id)
    _ask(client, h, conv_id)

    assert client.delete(f"/documents/{doc_id}", headers=h).status_code == 204
    detail = client.get(f"/conversations/{conv_id}", headers=h).json()
    assert len(detail["messages"]) == 2
    assert detail["document_id"] is None


def test_delete_conversation(client, make_user):
    h = make_user()
    conv_id = _new_chat(client, h)
    assert client.delete(f"/conversations/{conv_id}", headers=h).status_code == 204
    assert client.get("/conversations", headers=h).json() == []


def test_blank_message_rejected(client, make_user):
    h = make_user()
    conv_id = _new_chat(client, h)
    assert _ask(client, h, conv_id, "   ").status_code == 422


def test_prompt_has_numbered_sources_and_history():
    sources = [
        {"filename": "a.pdf", "page": 3, "text": "Alpha text"},
        {"filename": "b.txt", "page": None, "text": "Beta text"},
    ]
    prompt = build_prompt(
        "What is alpha?", sources, [("user", "hi"), ("assistant", "hello")]
    )
    assert "[1] (a.pdf, page 3)" in prompt
    assert "[2] (b.txt)" in prompt
    assert "User: hi" in prompt
    assert "Assistant: hello" in prompt
    assert prompt.rstrip().endswith("QUESTION: What is alpha?")