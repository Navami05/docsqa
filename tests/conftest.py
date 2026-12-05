import os

os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import app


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
    # Keep test uploads out of the real data folder.
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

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