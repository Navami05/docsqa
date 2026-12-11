from pydantic import BaseModel, Field
from datetime import datetime

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)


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