from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings
from app.models import Chunk
from app.services import embeddings

BATCH_SIZE = 128


@lru_cache(maxsize=8)
def _collection(path: str):
    client = chromadb.PersistentClient(
        path=path, settings=ChromaSettings(anonymized_telemetry=False)
    )
    return client.get_or_create_collection(
        name="chunks", metadata={"hnsw:space": "cosine"}
    )


def _col():
    return _collection(settings.chroma_dir)


def add_chunks(chunks: list[Chunk], filename: str) -> None:
    """Embed chunks and store them. Each chunk must already have a database id."""
    for i in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[i : i + BATCH_SIZE]
        texts = [c.content for c in batch]
        metadatas = []
        for c in batch:
            meta = {
                "user_id": c.user_id,
                "document_id": c.document_id,
                "chunk_id": c.id,
                "chunk_index": c.chunk_index,
                "filename": filename,
            }
            if c.page is not None:  # Chroma metadata cannot hold None
                meta["page"] = c.page
            metadatas.append(meta)

        _col().add(
            ids=[str(c.id) for c in batch],
            embeddings=embeddings.embed_texts(texts),
            documents=texts,
            metadatas=metadatas,
        )


def search(query: str, user_id: int, k: int = 5, document_id: int | None = None):
    """Nearest chunks to the query, restricted to ONE user's documents."""
    where: dict = {"user_id": user_id}
    if document_id is not None:
        where = {"$and": [{"user_id": user_id}, {"document_id": document_id}]}

    col = _col()
    if col.count() == 0:
        return []

    res = col.query(
        query_embeddings=embeddings.embed_texts([query]),
        n_results=k,
        where=where,
    )

    hits = []
    for chunk_id, text, meta, dist in zip(
        res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        hits.append(
            {
                "chunk_id": int(chunk_id),
                "document_id": meta["document_id"],
                "filename": meta["filename"],
                "page": meta.get("page"),
                "text": text,
                "score": round(1 - dist, 4),
            }
        )
    return hits


def delete_document(document_id: int) -> None:
    _col().delete(where={"document_id": document_id})