import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.agent import Agent
from app.models.document import Document
from app.models.user import User
from app.schemas.agent import AgentCreate, AgentOut, AgentPublicOut, AgentUpdate

router = APIRouter(prefix="/agents", tags=["agents"])


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "agent"
    return f"{base}-{uuid.uuid4().hex[:8]}"


@router.get("", response_model=list[AgentOut])
async def list_agents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Agent]:
    result = await db.execute(
        select(Agent).where(Agent.owner_id == user.id).order_by(Agent.id.desc())
    )
    return list(result.scalars().all())


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    agent = Agent(owner_id=user.id, **payload.model_dump())
    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    return agent


@router.get("/public/{slug}", response_model=AgentPublicOut)
async def get_public_agent(slug: str, db: AsyncSession = Depends(get_db)) -> Agent:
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
    return agent


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    agent = await _owned_agent(db, user.id, agent_id)
    return agent


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(
    agent_id: int,
    payload: AgentUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    agent = await _owned_agent(db, user.id, agent_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(agent, key, value)
    if payload.is_published is True and not agent.public_slug:
        agent.public_slug = slugify(agent.name)
    await db.flush()
    await db.refresh(agent)
    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    agent = await _owned_agent(db, user.id, agent_id)
    document_paths = await db.execute(
        select(Document.file_path).where(Document.agent_id == agent_id)
    )
    for (file_path,) in document_paths.all():
        path = Path(file_path) if file_path else None
        if path and path.is_file():
            path.unlink(missing_ok=True)
    await db.delete(agent)
    await db.flush()


@router.post("/{agent_id}/publish", response_model=AgentOut)
async def publish_agent(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    agent = await _owned_agent(db, user.id, agent_id)
    agent.is_published = True
    agent.is_available = True
    if not agent.public_slug:
        agent.public_slug = slugify(agent.name)
    await db.flush()
    await db.refresh(agent)
    return agent


@router.post("/{agent_id}/unpublish", response_model=AgentOut)
async def unpublish_agent(
    agent_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    agent = await _owned_agent(db, user.id, agent_id)
    agent.is_published = False
    await db.flush()
    await db.refresh(agent)
    return agent


async def _owned_agent(db: AsyncSession, user_id: int, agent_id: int) -> Agent:
    result = await db.execute(
        select(Agent)
        .where(Agent.id == agent_id, Agent.owner_id == user_id)
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent
