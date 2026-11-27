import logging
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.agents import _owned_agent
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.agent import Agent
from app.models.user import User
from app.core.config import get_settings
from app.services.redis_client import RateLimitExceeded, SessionBusy, enforce_rate_limit
from app.services.analytics import log_error_event
from app.services.voice import (
    handle_audio_turn,
    handle_text_turn,
    handle_tool_confirmation,
    new_session_id,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/session")
async def create_session(user: User = Depends(get_current_user)) -> dict:
    return {"session_id": new_session_id()}


@router.post("/agents/{agent_id}/turn")
async def voice_turn(
    agent_id: int,
    session_id: str = Form(...),
    source: str = Form("playground"),
    text: str | None = Form(None),
    audio: UploadFile | None = File(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _owned_agent(db, user.id, agent_id)
    settings = get_settings()
    try:
        await enforce_rate_limit(
            f"authenticated:{user.id}:{agent_id}",
            settings.authenticated_rate_limit,
            settings.authenticated_rate_window_seconds,
        )
    except RateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail="Rate limit exceeded") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable") from exc
    if source != "playground":
        raise HTTPException(status_code=400, detail="Invalid voice source")
    if text is not None and len(text) > settings.max_text_chars:
        raise HTTPException(status_code=413, detail="Text input is too large")
    try:
        if text:
            return await handle_text_turn(
                db,
                agent_id=agent_id,
                session_id=session_id,
                text=text,
                user_id=user.id,
                source=source,
            )
        if audio is None:
            raise HTTPException(status_code=400, detail="Provide text or audio")
        audio_bytes = await audio.read(settings.max_audio_bytes + 1)
        if len(audio_bytes) > settings.max_audio_bytes:
            raise HTTPException(status_code=413, detail="Audio input is too large")
        return await handle_audio_turn(
            db,
            agent_id=agent_id,
            session_id=session_id,
            audio_bytes=audio_bytes,
            filename=audio.filename or "audio.webm",
            user_id=user.id,
            source=source,
        )
    except HTTPException:
        raise
    except SessionBusy as exc:
        raise HTTPException(status_code=409, detail="Another turn is already running for this session") from exc
    except RuntimeError as exc:
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="voice",
            error_code=type(exc).__name__,
        )
        logger.exception("voice turn unavailable reference=%s", error_id)
        raise HTTPException(status_code=503, detail=f"Voice service unavailable ({error_id})") from exc
    except ValueError as exc:
        if str(exc) == "Agent not found":
            raise HTTPException(status_code=404, detail="Agent not found") from exc
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="validation",
            error_code=type(exc).__name__,
        )
        raise HTTPException(status_code=400, detail="Invalid voice input") from exc
    except Exception as exc:  # noqa: BLE001
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="voice",
            error_code=type(exc).__name__,
        )
        logger.exception("voice turn failed reference=%s", error_id)
        raise HTTPException(status_code=500, detail=f"Voice turn failed ({error_id})") from exc
@router.post("/agents/{agent_id}/confirm")
async def voice_confirm(
    agent_id: int,
    session_id: str = Form(...),
    confirmation_id: str = Form(...),
    approved: bool = Form(...),
    source: str = Form("playground"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _owned_agent(db, user.id, agent_id)
    settings = get_settings()
    try:
        await enforce_rate_limit(
            f"authenticated:{user.id}:{agent_id}",
            settings.authenticated_rate_limit,
            settings.authenticated_rate_window_seconds,
        )
    except RateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail="Rate limit exceeded") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable") from exc
    if source != "playground":
        raise HTTPException(status_code=400, detail="Invalid voice source")
    try:
        return await handle_tool_confirmation(
            db,
            agent_id=agent_id,
            session_id=session_id,
            confirmation_id=confirmation_id,
            approved=approved,
            user_id=user.id,
            source=source,
        )
    except SessionBusy as exc:
        raise HTTPException(status_code=409, detail="Another turn is already running for this session") from exc
    except ValueError as exc:
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="confirmation_validation",
            error_code=type(exc).__name__,
        )
        raise HTTPException(status_code=400, detail="Invalid confirmation request") from exc
    except RuntimeError as exc:
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="confirmation",
            error_code=type(exc).__name__,
        )
        logger.exception("confirmation unavailable reference=%s", error_id)
        raise HTTPException(status_code=503, detail=f"Confirmation service unavailable ({error_id})") from exc
    except Exception as exc:  # noqa: BLE001
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent_id,
            user_id=user.id,
            stage="confirmation",
            error_code=type(exc).__name__,
        )
        logger.exception("confirmation failed reference=%s", error_id)
        raise HTTPException(status_code=500, detail=f"Confirmation failed ({error_id})") from exc


@router.post("/public/{slug}/turn")
async def public_voice_turn(
    request: Request,
    slug: str,
    session_id: str = Form(...),
    text: str | None = Form(None),
    audio: UploadFile | None = File(None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    settings = get_settings()
    client_host = request.client.host if request.client else "unknown"
    try:
        await enforce_rate_limit(
            f"public:{slug}:{client_host}",
            settings.public_rate_limit,
            settings.public_rate_window_seconds,
        )
    except RateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail="Rate limit exceeded") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable") from exc
    result = await db.execute(
        select(Agent).where(
            Agent.public_slug == slug,
            Agent.is_published.is_(True),
            Agent.is_available.is_(True),
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Published agent not found")
    try:
        if text is not None and len(text) > settings.max_text_chars:
            raise HTTPException(status_code=413, detail="Text input is too large")
        if text:
            return await handle_text_turn(
                db,
                agent_id=agent.id,
                session_id=session_id,
                text=text,
                user_id=None,
                source="public",
            )
        if audio is None:
            raise HTTPException(status_code=400, detail="Provide text or audio")
        audio_bytes = await audio.read(settings.max_audio_bytes + 1)
        if len(audio_bytes) > settings.max_audio_bytes:
            raise HTTPException(status_code=413, detail="Audio input is too large")
        return await handle_audio_turn(
            db,
            agent_id=agent.id,
            session_id=session_id,
            audio_bytes=audio_bytes,
            filename=audio.filename or "audio.webm",
            user_id=None,
            source="public",
        )
    except HTTPException:
        raise
    except SessionBusy as exc:
        raise HTTPException(status_code=409, detail="Another turn is already running for this session") from exc
    except ValueError as exc:
        await log_error_event(
            agent_id=agent.id,
            user_id=None,
            stage="validation",
            error_code=type(exc).__name__,
        )
        raise HTTPException(status_code=400, detail="Invalid voice input") from exc
    except RuntimeError as exc:
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent.id if agent else None,
            user_id=None,
            stage="voice",
            error_code=type(exc).__name__,
        )
        logger.exception("public voice turn unavailable reference=%s", error_id)
        raise HTTPException(status_code=503, detail=f"Voice service unavailable ({error_id})") from exc
    except Exception as exc:  # noqa: BLE001
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=agent.id if agent else None,
            user_id=None,
            stage="voice",
            error_code=type(exc).__name__,
        )
        logger.exception("public voice turn failed reference=%s", error_id)
        raise HTTPException(status_code=500, detail=f"Voice turn failed ({error_id})") from exc
