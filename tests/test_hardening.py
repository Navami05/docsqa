import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.database import Base
from app.models import Document, User
from app.services.processing import fail_interrupted_documents


def test_weak_jwt_secret_is_rejected():
    with pytest.raises(ValidationError):
        Settings(jwt_secret="too-short")


def test_interrupted_documents_are_marked_failed():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as db:
        user = User(username="alice", password_hash="x")
        db.add(user)
        db.commit()
        db.add_all(
            [
                Document(user_id=user.id, filename="a.pdf", stored_name="a.pdf", status="processing"),
                Document(user_id=user.id, filename="b.pdf", stored_name="b.pdf", status="ready"),
            ]
        )
        db.commit()

    assert fail_interrupted_documents(Session) == 1

    with Session() as db:
        docs = {d.filename: d for d in db.scalars(select(Document))}
    assert docs["a.pdf"].status == "failed"
    assert "interrupted" in docs["a.pdf"].error
    assert docs["b.pdf"].status == "ready"