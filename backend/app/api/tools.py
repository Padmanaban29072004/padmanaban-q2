import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.agents import _owned_agent
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.tool import AgentTool, Tool
from app.models.user import User
from app.models.conversation import Conversation
from app.schemas.tool import AgentToolAttach, AgentToolOut, ToolConfirmRequest, ToolOut
from app.services.analytics import log_error_event
from app.services.redis_client import RateLimitExceeded, SessionBusy, enforce_rate_limit
from app.services.voice import handle_tool_confirmation

router = APIRouter(tags=["tools"])
logger = logging.getLogger(__name__)


@router.get("/tools", response_model=list[ToolOut])
async def list_tools(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Tool]:
    result = await db.execute(select(Tool).order_by(Tool.id.asc()))
    return list(result.scalars().all())


@router.get("/agents/{agent_id}/tools", response_model=list[AgentToolOut])
async def list_agent_tools(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AgentTool]:
    await _owned_agent(db, user.id, agent_id)
    result = await db.execute(
        select(AgentTool)
        .where(AgentTool.agent_id == agent_id)
        .options(selectinload(AgentTool.tool))
    )
    return list(result.scalars().all())


@router.post("/agents/{agent_id}/tools", response_model=AgentToolOut)
async def attach_tool(
    agent_id: int,
    payload: AgentToolAttach,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentTool:
    await _owned_agent(db, user.id, agent_id)
    tool = await db.get(Tool, payload.tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    existing = await db.execute(
        select(AgentTool).where(AgentTool.agent_id == agent_id, AgentTool.tool_id == payload.tool_id)
    )
    at = existing.scalar_one_or_none()
    if at:
        at.enabled = payload.enabled
        at.config_json = payload.config_json
    else:
        at = AgentTool(
            agent_id=agent_id,
            tool_id=payload.tool_id,
            enabled=payload.enabled,
            config_json=payload.config_json,
        )
        db.add(at)
    await db.flush()
    result = await db.execute(
        select(AgentTool).where(AgentTool.id == at.id).options(selectinload(AgentTool.tool))
    )
    return result.scalar_one()


@router.delete("/agents/{agent_id}/tools/{agent_tool_id}", status_code=204)
async def detach_tool(
    agent_id: int,
    agent_tool_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _owned_agent(db, user.id, agent_id)
    result = await db.execute(
        select(AgentTool).where(AgentTool.id == agent_tool_id, AgentTool.agent_id == agent_id)
    )
    at = result.scalar_one_or_none()
    if not at:
        raise HTTPException(status_code=404, detail="Agent tool not found")
    await db.delete(at)
    await db.flush()


@router.post("/tools/confirm")
async def confirm_tool(
    payload: ToolConfirmRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _owned_agent(db, user.id, payload.agent_id)
    settings = get_settings()
    try:
        await enforce_rate_limit(
            f"authenticated:{user.id}:{payload.agent_id}",
            settings.authenticated_rate_limit,
            settings.authenticated_rate_window_seconds,
        )
    except RateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail="Rate limit exceeded") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable") from exc
    conversation_result = await db.execute(
        select(Conversation).where(
            Conversation.id == payload.conversation_id,
            Conversation.agent_id == payload.agent_id,
            Conversation.user_id == user.id,
            Conversation.session_id == payload.session_id,
            Conversation.source == "playground",
        )
    )
    if conversation_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=400, detail="Invalid confirmation request")
    try:
        return await handle_tool_confirmation(
            db,
            agent_id=payload.agent_id,
            session_id=payload.session_id,
            confirmation_id=payload.confirmation_id,
            approved=payload.approved,
            user_id=user.id,
            source="playground",
        )
    except SessionBusy as exc:
        raise HTTPException(status_code=409, detail="Another turn is already running for this session") from exc
    except ValueError as exc:
        await log_error_event(
            agent_id=payload.agent_id,
            user_id=user.id,
            stage="confirmation_validation",
            error_code=type(exc).__name__,
        )
        raise HTTPException(status_code=400, detail="Invalid confirmation request") from exc
    except RuntimeError as exc:
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=payload.agent_id,
            user_id=user.id,
            stage="confirmation",
            error_code=type(exc).__name__,
        )
        logger.exception("tool confirmation unavailable reference=%s", error_id)
        raise HTTPException(status_code=503, detail=f"Confirmation service unavailable ({error_id})") from exc
    except Exception as exc:  # noqa: BLE001
        error_id = uuid.uuid4().hex[:12]
        await log_error_event(
            agent_id=payload.agent_id,
            user_id=user.id,
            stage="confirmation",
            error_code=type(exc).__name__,
        )
        logger.exception("tool confirmation failed reference=%s", error_id)
        raise HTTPException(status_code=500, detail=f"Confirmation failed ({error_id})") from exc
