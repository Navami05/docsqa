import pytest

from app.services.chunking import chunk_text

LONG_TEXT = " ".join(f"Sentence number {i} is here." for i in range(300))


def test_empty_text_gives_no_chunks():
    assert chunk_text("   \n  ") == []


def test_short_text_is_one_chunk():
    assert chunk_text("Hello world.") == ["Hello world."]


def test_long_text_respects_chunk_size():
    chunks = chunk_text(LONG_TEXT, chunk_size=400, overlap=80)
    assert len(chunks) > 3
    assert all(len(c) <= 400 for c in chunks)


def test_consecutive_chunks_overlap():
    chunks = chunk_text(LONG_TEXT, chunk_size=400, overlap=80)
    assert chunks[1][:20] in chunks[0]


def test_invalid_overlap_rejected():
    with pytest.raises(ValueError):
        chunk_text("abc", chunk_size=100, overlap=100)