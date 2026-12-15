import logging
import time
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Chunk, Document
from app.services import vectorstore
from app.services.chunking import chunk_text
from app.services.extract import extract_pages
from app.services.quality import reject_reason

log = logging.getLogger(__name__)

INTERRUPTED_MESSAGE = (
    "Processing was interrupted by a server restart. Please upload the file again."
)


def _ingest(db: Session, doc: Document) -> int:
    """Chunk, filter, embed and store a document. Returns how many chunks were skipped."""
    path = Path(settings.upload_dir) / doc.stored_name
    new_chunks: list[Chunk] = []
    skipped = 0

    for page, text in extract_pages(path):
        for piece in chunk_text(text, settings.chunk_size, settings.chunk_overlap):
            if reject_reason(piece, settings.min_chunk_chars, settings.min_alpha_ratio):
                skipped += 1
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
    return skipped


def _remove_vectors(document_id: int) -> None:
    try:
        vectorstore.delete_document(document_id)
    except Exception:
        pass  # best effort: never hide the original error


def process_document(document_id: int) -> None:
    """Runs after the upload response is sent. Uses its own DB session."""
    db = SessionLocal()
    started = time.perf_counter()
    try:
        doc = db.get(Document, document_id)
        if doc is None:
            return
        try:
            skipped = _ingest(db, doc)
            doc.status = "ready"
            log.info(
                "document %s ready: %d chunks, %d skipped, %.1fs",
                document_id, doc.num_chunks, skipped, time.perf_counter() - started,
            )
        except Exception as exc:
            db.rollback()
            _remove_vectors(document_id)
            doc.status = "failed"
            doc.error = str(exc)[:500]
            log.warning("document %s failed: %s", document_id, doc.error)
        db.commit()
    finally:
        db.close()


def fail_interrupted_documents(session_factory=None) -> int:
    """Mark documents left in 'processing' (for example by a restart) as failed."""
    factory = session_factory or SessionLocal
    with factory() as db:
        result = db.execute(
            update(Document)
            .where(Document.status == "processing")
            .values(status="failed", error=INTERRUPTED_MESSAGE)
        )
        count = result.rowcount
        db.commit()
    if count:
        log.warning("marked %d interrupted document(s) as failed", count)
    return count