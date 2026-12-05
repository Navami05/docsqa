from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Chunk, Document
from app.services.chunking import chunk_text
from app.services.extract import extract_pages


def _ingest(db: Session, doc: Document) -> None:
    path = Path(settings.upload_dir) / doc.stored_name
    index = 0
    for page, text in extract_pages(path):
        for piece in chunk_text(text, settings.chunk_size, settings.chunk_overlap):
            db.add(
                Chunk(
                    document_id=doc.id,
                    user_id=doc.user_id,
                    chunk_index=index,
                    page=page,
                    content=piece,
                )
            )
            index += 1

    if index == 0:
        raise ValueError("No extractable text found (scanned PDF or empty file).")
    doc.num_chunks = index


def process_document(document_id: int) -> None:
    """Runs after the upload response is sent. Uses its own DB session."""
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        try:
            _ingest(db, doc)
            doc.status = "ready"
        except Exception as exc:
            db.rollback()
            doc.status = "failed"
            doc.error = str(exc)[:500]
        db.commit()
    finally:
        db.close()