import hashlib
import math
import os
import re

os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.ratelimit import limiter


def _fake_embed(texts):
    vectors = []
    for text in texts:
        v = [0.0] * 512
        for word in re.findall(r"\w+", text.lower()):
            bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % 512
            v[bucket] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vectors.append([x / norm for x in v])
    return vectors


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.embed_texts", _fake_embed)


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    monkeypatch.setattr(
        "app.services.llm.generate_answer",
        lambda question, sources, history: "Answer from sources [1].",
    )


@pytest.fixture(autouse=True)
def reset_rate_limits():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # Background tasks open their own session, so point them at the test DB too.
    monkeypatch.setattr("app.services.processing.SessionLocal", TestingSession)
    # Keep test files and vectors out of the real data folder.
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "chroma_dir", str(tmp_path / "chroma"))
    # Pin the threshold so your .env tuning can't change test results.
    monkeypatch.setattr(settings, "min_score", 0.2)
    monkeypatch.setattr(settings, "signup_code", "")
    
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(client):
    def _make(username="alice"):
        client.post(
            "/auth/register", json={"username": username, "password": "password123"}
        )
        token = client.post(
            "/auth/login", data={"username": username, "password": "password123"}
        ).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make