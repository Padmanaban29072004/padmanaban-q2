import pytest

from app.services.rag import (
    chunk_text,
    cosine_similarity,
    extract_document_with_timeout,
    extract_text_from_file,
)


def test_chunk_text_basic():
    text = "word " * 500
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    assert len(chunks) > 1
    assert all(len(c) <= 100 for c in chunks)


def test_chunk_empty():
    assert chunk_text("   ") == []


def test_chunk_text_enforces_chunk_limit():
    with pytest.raises(ValueError, match="too many chunks"):
        chunk_text("word " * 500, chunk_size=100, overlap=20, max_chunks=2)


def test_text_extraction_is_bounded(tmp_path):
    path = tmp_path / "large.txt"
    path.write_text("x" * 101, encoding="utf-8")
    with pytest.raises(ValueError, match="too large"):
        extract_text_from_file(path, max_chars=100)


@pytest.mark.asyncio
async def test_document_extraction_runs_in_bounded_child_process():
    text = await extract_document_with_timeout(
        content_blob=b"bounded extraction",
        file_path=None,
        filename="note.txt",
        content_type="text/plain",
        max_chars=100,
        max_pages=1,
        timeout_seconds=10,
    )
    assert text == "bounded extraction"


def test_cosine_similarity():
    a = [1.0, 0.0, 0.0]
    b = [1.0, 0.0, 0.0]
    c = [0.0, 1.0, 0.0]
    assert abs(cosine_similarity(a, b) - 1.0) < 1e-6
    assert abs(cosine_similarity(a, c)) < 1e-6
