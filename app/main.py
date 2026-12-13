from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (registers tables)
from app.database import Base, engine
from app.routers import auth, conversations, documents, search


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="DocsQA", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(search.router)
app.include_router(conversations.router)


@app.get("/health")
def health():
    return {"status": "ok"}