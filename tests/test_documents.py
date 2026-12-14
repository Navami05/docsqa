from pathlib import Path

from app.config import settings


def _upload(client, headers, name="notes.txt", content=b"hello world. " * 200):
    return client.post(
        "/documents", headers=headers, files={"file": (name, content, "text/plain")}
    )


def test_upload_requires_auth(client):
    r = client.post("/documents", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 401


def test_upload_is_processed_into_chunks(client, make_user):
    h = make_user()
    r = _upload(client, h)
    assert r.status_code == 202
    doc = client.get(f"/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "ready"
    assert doc["num_chunks"] > 1


def test_unsupported_type_rejected(client, make_user):
    r = _upload(client, make_user(), name="malware.exe")
    assert r.status_code == 415


def test_fake_pdf_rejected(client, make_user):
    r = _upload(client, make_user(), name="fake.pdf", content=b"not a pdf")
    assert r.status_code == 400


def test_empty_file_rejected(client, make_user):
    r = _upload(client, make_user(), content=b"")
    assert r.status_code == 400


def test_oversized_file_rejected(client, make_user, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    r = _upload(client, make_user(), content=b"x")
    assert r.status_code == 413


def test_file_without_text_is_marked_failed(client, make_user):
    h = make_user()
    r = _upload(client, h, content=b"   \n   \n  ")
    doc = client.get(f"/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "failed"
    assert "No extractable text" in doc["error"]


def test_path_traversal_filename_is_neutralised(client, make_user):
    h = make_user()
    r = _upload(client, h, name="../../evil.txt")
    assert r.json()["filename"] == "evil.txt"


def test_users_cannot_see_each_others_documents(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    doc_id = _upload(client, alice).json()["id"]

    assert client.get("/documents", headers=bob).json() == []
    assert client.get(f"/documents/{doc_id}", headers=bob).status_code == 404
    assert client.delete(f"/documents/{doc_id}", headers=bob).status_code == 404
    # Alice still has it
    assert client.get(f"/documents/{doc_id}", headers=alice).status_code == 200


def test_delete_removes_document_and_file(client, make_user):
    h = make_user()
    doc_id = _upload(client, h).json()["id"]
    assert client.delete(f"/documents/{doc_id}", headers=h).status_code == 204
    assert client.get("/documents", headers=h).json() == []
    assert list(Path(settings.upload_dir).glob("*")) == []

def test_duplicate_upload_is_rejected(client, make_user):
    h = make_user()
    assert _upload(client, h).status_code == 202
    r = _upload(client, h)
    assert r.status_code == 409
    assert "already uploaded" in r.json()["detail"]
    assert len(client.get("/documents", headers=h).json()) == 1


def test_same_content_under_another_name_is_a_duplicate(client, make_user):
    h = make_user()
    assert _upload(client, h, name="a.txt").status_code == 202
    assert _upload(client, h, name="b.txt").status_code == 409


def test_same_file_is_allowed_for_different_users(client, make_user):
    alice, bob = make_user("alice"), make_user("bob")
    assert _upload(client, alice).status_code == 202
    assert _upload(client, bob).status_code == 202


def test_same_name_different_content_is_a_new_version(client, make_user):
    h = make_user()
    assert _upload(client, h, content=b"first version of the notes. " * 30).status_code == 202
    assert _upload(client, h, content=b"second version of the notes. " * 30).status_code == 202
    assert len(client.get("/documents", headers=h).json()) == 2


def test_reupload_after_delete_is_allowed(client, make_user):
    h = make_user()
    doc_id = _upload(client, h).json()["id"]
    assert client.delete(f"/documents/{doc_id}", headers=h).status_code == 204
    assert _upload(client, h).status_code == 202


def test_failed_upload_can_be_retried(client, make_user):
    h = make_user()
    blank = b"   \n   \n  "
    first = _upload(client, h, content=blank).json()["id"]
    assert client.get(f"/documents/{first}", headers=h).json()["status"] == "failed"

    assert _upload(client, h, content=blank).status_code == 202
    assert len(client.get("/documents", headers=h).json()) == 1
    assert len(list(Path(settings.upload_dir).glob("*"))) == 1  # old file removed