from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Chunk, Document
from app.services import vectorstore
from app.services.chunking import chunk_text
from app.services.extract import extract_pages
from app.services.quality import reject_reason


def _ingest(db: Session, doc: Document) -> None:
    path = Path(settings.upload_dir) / doc.stored_name
    new_chunks: list[Chunk] = []

    for page, text in extract_pages(path):
        for piece in chunk_text(text, settings.chunk_size, settings.chunk_overlap):
            if reject_reason(piece, settings.min_chunk_chars, settings.min_alpha_ratio):
                continue
            chunk = Chunk(
                document_id=doc.id,
                user_id=doc.user_id,
                chunk_index=len(new_chunks),
                page=page,
                content=piece,
            )
            db.add(chunk)
            new_chunks.append(chunk)

    if not new_chunks:
        raise ValueError(
            "No extractable text found (scanned PDF, empty file, "
            "or no chunk passed the quality filter)."
        )
    db.flush()  # assigns database ids to the new chunks
    vectorstore.add_chunks(new_chunks, doc.filename)
    doc.num_chunks = len(new_chunks)


def _remove_vectors(document_id: int) -> None:
    try:
        vectorstore.delete_document(document_id)
    except Exception:
        pass  # best effort: never hide the original error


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
            _remove_vectors(document_id)
            doc.status = "failed"
            doc.error = str(exc)[:500]
        db.commit()
    finally:
        db.close()