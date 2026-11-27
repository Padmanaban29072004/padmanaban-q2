import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.agents import _owned_agent
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.document import Document
from app.models.user import User
from app.schemas.document import DocumentOut
from app.services.rag import process_document
from app.services.redis_client import SessionBusy, session_lock

router = APIRouter(prefix="/agents/{agent_id}/documents", tags=["documents"])


def safe_upload_path(upload_dir: str | Path, agent_id: int, filename: str) -> Path:
    root = (Path(upload_dir) / str(agent_id)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    # Treat both separator styles as path separators so Windows-style names
    # cannot smuggle directories into the stored file name on POSIX systems.
    normalized_name = str(filename).replace("\\", "/")
    safe_filename = Path(normalized_name).name.strip() or "upload.txt"
    candidate = (root / f"{uuid.uuid4().hex}_{safe_filename}").resolve()
    if candidate.parent != root:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return candidate


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    await _owned_agent(db, user.id, agent_id)
    result = await db.execute(
        select(Document).where(Document.agent_id == agent_id).order_by(Document.id.desc())
    )
    return list(result.scalars().all())


async def _store_document(
    db: AsyncSession,
    *,
    agent_id: int,
    file: UploadFile,
    settings,
) -> Document:
    current_size_result = await db.execute(
        select(func.coalesce(func.sum(func.length(Document.content_blob)), 0)).where(
            Document.agent_id == agent_id
        )
    )
    current_size = int(current_size_result.scalar_one() or 0)
    legacy_paths = await db.execute(
        select(Document.file_path).where(
            Document.agent_id == agent_id,
            Document.content_blob.is_(None),
            Document.file_path != "",
        )
    )
    for (file_path,) in legacy_paths.all():
        try:
            current_size += Path(file_path).stat().st_size
        except (FileNotFoundError, OSError):
            continue
    if current_size >= settings.max_agent_storage_bytes:
        raise HTTPException(status_code=413, detail="Agent document storage quota exceeded")

    filename = file.filename or "upload.txt"
    suffix = Path(filename).suffix.lower()
    allowed_suffixes = {".pdf", ".txt", ".md", ".docx", ".csv"}
    if suffix not in allowed_suffixes:
        raise HTTPException(status_code=415, detail="Unsupported document type")
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Document is too large")
    if current_size + len(content) > settings.max_agent_storage_bytes:
        raise HTTPException(status_code=413, detail="Agent document storage quota exceeded")
    if suffix == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="Invalid PDF file")
    if suffix == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=415, detail="Invalid DOCX file")

    doc = Document(
        agent_id=agent_id,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        file_path="",
        content_blob=content,
        status="pending",
    )
    db.add(doc)
    await db.flush()
    await db.commit()
    return doc


@router.post("", response_model=DocumentOut)
async def upload_document(
    agent_id: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    await _owned_agent(db, user.id, agent_id)
    settings = get_settings()
    try:
        async with session_lock(f"document-quota:{agent_id}"):
            doc = await _store_document(
                db,
                agent_id=agent_id,
                file=file,
                settings=settings,
            )
    except SessionBusy as exc:
        raise HTTPException(status_code=409, detail="Another document upload is in progress") from exc

    # Process synchronously for simplicity (could be background task)
    await process_document(db, doc)
    await db.refresh(doc)
    return doc


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    agent_id: int,
    document_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _owned_agent(db, user.id, agent_id)
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.agent_id == agent_id)
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    path = Path(doc.file_path) if doc.file_path else None
    if path and path.is_file():
        path.unlink(missing_ok=True)
    await db.delete(doc)
    await db.flush()
