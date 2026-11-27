import asyncio
import json
import logging
import multiprocessing
import math
import re
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.document import Document, DocumentChunk
from app.services.openai_client import get_openai_client

try:
    import docx
except ImportError:
    docx = None

logger = logging.getLogger(__name__)
_EXTRACTION_ADMISSION = asyncio.Semaphore(2)


def _extract_document_payload(
    content_blob: bytes | None,
    file_path: str | None,
    filename: str,
    content_type: str,
    max_chars: int,
    max_pages: int,
) -> str:
    temporary_path: Path | None = None
    try:
        if content_blob is not None:
            suffix = Path(filename).suffix or ".txt"
            with NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
                temp_file.write(content_blob)
                temporary_path = Path(temp_file.name)
            path = temporary_path
        elif file_path:
            path = Path(file_path)
        else:
            raise ValueError("Document has no content")
        return extract_text_from_file(
            path,
            content_type,
            max_chars=max_chars,
            max_pages=max_pages,
        )
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _extract_document_worker(
    content_blob: bytes | None,
    file_path: str | None,
    filename: str,
    content_type: str,
    max_chars: int,
    max_pages: int,
    connection,
) -> None:
    try:
        connection.send(
            (
                "ok",
                _extract_document_payload(
                    content_blob,
                    file_path,
                    filename,
                    content_type,
                    max_chars,
                    max_pages,
                ),
            )
        )
    except Exception as exc:  # noqa: BLE001
        connection.send(("error", type(exc).__name__, str(exc)))
    finally:
        connection.close()


async def extract_document_with_timeout(
    *,
    content_blob: bytes | None,
    file_path: str | None,
    filename: str,
    content_type: str,
    max_chars: int,
    max_pages: int,
    timeout_seconds: int,
) -> str:
    await _EXTRACTION_ADMISSION.acquire()
    process = None
    parent_connection = None
    child_connection = None
    try:
        context = multiprocessing.get_context("spawn")
        parent_connection, child_connection = context.Pipe(duplex=False)
        process = context.Process(
            target=_extract_document_worker,
            args=(
                content_blob,
                file_path,
                filename,
                content_type,
                max_chars,
                max_pages,
                child_connection,
            ),
        )
        process.start()
        child_connection.close()
        child_connection = None
        has_result = await asyncio.to_thread(parent_connection.poll, timeout_seconds)
        if not has_result:
            process.terminate()
            await asyncio.to_thread(process.join)
            raise TimeoutError("Document extraction timed out")
        result = parent_connection.recv()
        await asyncio.to_thread(process.join)
        if result[0] == "error":
            raise ValueError("Document extraction failed")
        return result[1]
    finally:
        if child_connection is not None:
            child_connection.close()
        if process is not None and process.is_alive():
            process.terminate()
            await asyncio.to_thread(process.join)
        if parent_connection is not None:
            parent_connection.close()
        _EXTRACTION_ADMISSION.release()


def extract_text_from_file(
    path: Path,
    content_type: str = "",
    *,
    max_chars: int | None = None,
    max_pages: int | None = None,
) -> str:
    settings = get_settings()
    max_chars = max_chars or settings.max_extracted_document_chars
    max_pages = max_pages or settings.max_document_pages

    def append_text(parts: list[str], text: str, total: int) -> int:
        total += len(text)
        if total > max_chars:
            raise ValueError("Extracted document is too large")
        parts.append(text)
        return total

    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv"} or content_type.startswith("text/"):
        with path.open("r", encoding="utf-8", errors="ignore") as file:
            text = file.read(max_chars + 1)
        if len(text) > max_chars:
            raise ValueError("Extracted document is too large")
        return text
    if suffix == ".pdf" or "pdf" in content_type:
        reader = PdfReader(str(path))
        if len(reader.pages) > max_pages:
            raise ValueError("Document contains too many pages")
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            total = append_text(parts, page.extract_text() or "", total)
        return "\n".join(parts)
    if suffix in {".docx"} and docx:
        with zipfile.ZipFile(path) as archive:
            uncompressed_size = sum(item.file_size for item in archive.infolist())
        if uncompressed_size > max(max_chars * 8, 20_000_000):
            raise ValueError("Document archive is too large")
        document = docx.Document(str(path))
        parts = []
        total = 0
        for paragraph in document.paragraphs:
            total = append_text(parts, paragraph.text, total)
        return "\n".join(parts)
    with path.open("r", encoding="utf-8", errors="ignore") as file:
        text = file.read(max_chars + 1)
    if len(text) > max_chars:
        raise ValueError("Extracted document is too large")
    return text


def chunk_text(
    text: str,
    chunk_size: int = 800,
    overlap: int = 100,
    max_chunks: int | None = None,
) -> list[str]:
    # A non-advancing window (overlap >= chunk_size) would loop forever, so the
    # parameters are validated before any slicing happens.
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if max_chunks is not None and len(chunks) > max_chunks:
            raise ValueError("Document contains too many chunks")
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return chunks


async def embed_texts(texts: list[str], api_key: str | None = None) -> list[list[float]]:
    if not texts:
        return []
    settings = get_settings()
    client = get_openai_client(api_key)
    response = await client.embeddings.create(model=settings.embedding_model, input=texts)
    return [item.embedding for item in response.data]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


async def process_document(db: AsyncSession, document: Document, api_key: str | None = None) -> None:
    document.status = "processing"
    await db.flush()
    try:
        settings = get_settings()
        text = await extract_document_with_timeout(
            content_blob=document.content_blob,
            file_path=document.file_path or None,
            filename=document.filename,
            content_type=document.content_type,
            max_chars=settings.max_extracted_document_chars,
            max_pages=settings.max_document_pages,
            timeout_seconds=settings.max_document_extraction_seconds,
        )
        chunks = chunk_text(text, max_chunks=settings.max_document_chunks)
        if not chunks:
            document.status = "failed"
            document.error_message = "No text extracted from document"
            await db.flush()
            return

        # Embed in batches
        embeddings: list[list[float]] = []
        batch_size = 32
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            embeddings.extend(await embed_texts(batch, api_key=api_key))

        for idx, (content, emb) in enumerate(zip(chunks, embeddings)):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    agent_id=document.agent_id,
                    chunk_index=idx,
                    content=content,
                    embedding_json=json.dumps(emb),
                )
            )
        document.status = "ready"
        document.error_message = None
        await db.flush()
    except Exception as exc:  # noqa: BLE001
        logger.exception("document processing failed document_id=%s", document.id)
        document.status = "failed"
        document.error_message = "Document processing failed"
        await db.flush()


async def retrieve_context(
    db: AsyncSession,
    agent_id: int,
    query: str,
    *,
    top_k: int = 4,
    api_key: str | None = None,
) -> list[str]:
    result = await db.execute(
        select(DocumentChunk)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.agent_id == agent_id, Document.status == "ready")
    )
    chunks = list(result.scalars().all())
    if not chunks:
        return []

    query_embeddings = await embed_texts([query], api_key=api_key)
    if not query_embeddings:
        return []
    query_emb = query_embeddings[0]
    scored: list[tuple[float, str]] = []
    for chunk in chunks:
        if not chunk.embedding_json:
            continue
        try:
            emb = json.loads(chunk.embedding_json)
        except (TypeError, json.JSONDecodeError):
            continue
        score = cosine_similarity(query_emb, emb)
        scored.append((score, chunk.content))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:top_k] if _]
