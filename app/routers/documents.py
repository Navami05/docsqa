import hashlib
import uuid
from pathlib import Path

from fastapi import (
    APIRouter, BackgroundTasks, Depends, File, HTTPException, Response, UploadFile,
)
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Conversation, Document, User
from app.ratelimit import limit_by_user
from app.schemas import DocumentOut
from app.services import vectorstore
from app.services.processing import process_document

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}


def _get_owned_document(db: Session, user: User, doc_id: int) -> Document:
    doc = db.scalar(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id)
    )
    if doc is None:
        raise HTTPException(404, "Document not found")
    return doc


def _remove_document(db: Session, doc: Document) -> None:
    """Delete a document's file, vectors and row. Chats about it are kept."""
    (Path(settings.upload_dir) / doc.stored_name).unlink(missing_ok=True)
    vectorstore.delete_document(doc.id)
    db.execute(
        update(Conversation)
        .where(Conversation.document_id == doc.id)
        .values(document_id=None)
    )
    db.delete(doc)
    db.commit()


@router.post(
    "",
    response_model=DocumentOut,
    status_code=202,
    dependencies=[Depends(limit_by_user("upload", "upload_limit", "upload_window_seconds"))],
)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    original_name = Path(file.filename or "").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Only .pdf, .txt and .md files are supported.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"File too large (max {settings.max_upload_mb} MB).")
    if not data:
        raise HTTPException(400, "File is empty.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(400, "File is not a valid PDF.")

    # Same content already uploaded by THIS user? (The check is per user, so it
    # never reveals whether someone else uploaded the same file.)
    content_hash = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.user_id == user.id, Document.content_hash == content_hash
        )
    )
    if existing is not None:
        if existing.status != "failed":
            raise HTTPException(
                409, f"You already uploaded this file as '{existing.filename}'."
            )
        _remove_document(db, existing)  # a failed upload can be retried

    stored_name = f"{uuid.uuid4().hex}{ext}"
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / stored_name).write_bytes(data)

    doc = Document(
        user_id=user.id,
        filename=original_name,
        stored_name=stored_name,
        content_hash=content_hash,
        status="processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    background.add_task(process_document, doc.id)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    stmt = (
        select(Document)
        .where(Document.user_id == user.id)
        .order_by(Document.created_at.desc())
    )
    return db.scalars(stmt).all()


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _get_owned_document(db, user, doc_id)


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _remove_document(db, _get_owned_document(db, user, doc_id))
    return Response(status_code=204)