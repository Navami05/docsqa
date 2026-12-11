from functools import lru_cache

from app.config import settings


@lru_cache(maxsize=1)
def _model():
    # Imported here so that importing this module is cheap and tests never load PyTorch.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.embedding_model)


def embed_texts(texts: list[str]) -> list[list[float]]:
    vectors = _model().encode(
        texts,
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return vectors.tolist()