from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, User
from app.schemas import SearchHit
from app.services import vectorstore

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=list[SearchHit])
def search_chunks(
    q: str = Query(min_length=2, max_length=500),
    document_id: int | None = None,
    k: int = Query(5, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if document_id is not None:
        doc = db.scalar(
            select(Document).where(
                Document.id == document_id, Document.user_id == user.id
            )
        )
        if doc is None:
            raise HTTPException(404, "Document not found")
        if doc.status != "ready":
            raise HTTPException(409, "Document is not ready yet.")

    return vectorstore.search(q, user.id, k, document_id)