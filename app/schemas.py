from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)
    invite_code: str = Field(default="", max_length=100)

class UserOut(BaseModel):
    id: int
    username: str

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class DocumentOut(BaseModel):
    id: int
    filename: str
    status: str
    num_chunks: int
    error: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SearchHit(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    page: int | None = None
    text: str
    score: float


class SourceOut(BaseModel):
    n: int
    document_id: int
    filename: str
    page: int | None = None
    snippet: str
    score: float


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message cannot be empty")
        return v


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    sources: list[SourceOut] = []
    created_at: datetime


class ConversationCreate(BaseModel):
    document_id: int | None = None
    title: str | None = Field(default=None, max_length=200)


class ConversationOut(BaseModel):
    id: int
    title: str
    document_id: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetail(ConversationOut):
    messages: list[MessageOut] = []