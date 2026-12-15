import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Conversation, Document, Message, User
from app.ratelimit import limit_by_user
from app.schemas import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    MessageCreate,
    MessageOut,
)
from app.services import llm, vectorstore
from app.services.retry import is_retryable

log = logging.getLogger(__name__)
router = APIRouter(prefix="/conversations", tags=["conversations"])

NOT_FOUND_ANSWER = "I couldn't find that in your documents."


def _owned_conversation(db: Session, user: User, conv_id: int) -> Conversation:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conv_id, Conversation.user_id == user.id
        )
    )
    if conv is None:
        raise HTTPException(404, "Conversation not found")
    return conv


def _ordered_messages(db: Session, conv_id: int) -> list[Message]:
    stmt = select(Message).where(Message.conversation_id == conv_id).order_by(Message.id)
    return list(db.scalars(stmt))


def _message_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        sources=json.loads(m.sources) if m.sources else [],
        created_at=m.created_at,
    )


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(
    data: ConversationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.document_id is not None:
        doc = db.scalar(
            select(Document).where(
                Document.id == data.document_id, Document.user_id == user.id
            )
        )
        if doc is None:
            raise HTTPException(404, "Document not found")
        if doc.status != "ready":
            raise HTTPException(409, "Document is not ready yet.")

    conv = Conversation(
        user_id=user.id,
        document_id=data.document_id,
        title=(data.title or "").strip() or "New chat",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.id.desc())
    )
    return db.scalars(stmt).all()


@router.get("/{conv_id}", response_model=ConversationDetail)
def get_conversation(
    conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    conv = _owned_conversation(db, user, conv_id)
    return ConversationDetail(
        id=conv.id,
        title=conv.title,
        document_id=conv.document_id,
        created_at=conv.created_at,
        messages=[_message_out(m) for m in _ordered_messages(db, conv.id)],
    )


@router.delete("/{conv_id}", status_code=204)
def delete_conversation(
    conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    conv = _owned_conversation(db, user, conv_id)
    db.delete(conv)
    db.commit()
    return Response(status_code=204)


@router.post(
    "/{conv_id}/messages",
    response_model=MessageOut,
    dependencies=[Depends(limit_by_user("chat", "chat_limit", "chat_window_seconds"))],
)
def send_message(
    conv_id: int,
    data: MessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _owned_conversation(db, user, conv_id)

    # 1. Retrieve, scoped to this user (and to one document if the chat has one).
    hits = [
        h
        for h in vectorstore.search(data.content, user.id, settings.top_k, conv.document_id)
        if h["score"] >= settings.min_score
    ]

    # 2. Answer.
    if hits:
        history = [
            (m.role, m.content)
            for m in _ordered_messages(db, conv.id)[-settings.history_messages :]
        ]
        try:
            answer = llm.generate_answer(data.content, hits, history)
        except Exception as exc:
            log.exception("LLM call failed")
            if is_retryable(exc):
                raise HTTPException(
                    503,
                    "The language model is busy right now. Please try again in a minute.",
                )
            raise HTTPException(
                502, "The language model is unavailable right now. Please try again."
            )
        sources = [
            {
                "n": i,
                "document_id": h["document_id"],
                "filename": h["filename"],
                "page": h["page"],
                "snippet": h["text"],
                "score": h["score"],
            }
            for i, h in enumerate(hits, start=1)
        ]
    else:
        answer, sources = NOT_FOUND_ANSWER, []

    # 3. Save the question and the answer together.
    db.add(Message(conversation_id=conv.id, role="user", content=data.content))
    reply = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        sources=json.dumps(sources) if sources else None,
    )
    db.add(reply)
    if conv.title == "New chat":
        conv.title = data.content[:60]
    db.commit()
    db.refresh(reply)
    log.info(
        "chat user=%s conv=%s retrieved=%d answered_by_model=%s",
        user.id, conv.id, len(hits), bool(hits),
    )
    return _message_out(reply)