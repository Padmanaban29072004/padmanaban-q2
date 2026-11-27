from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.agent import Agent
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas.conversation import ConversationOut, MessageOut

router = APIRouter(prefix="/conversations", tags=["conversations"])


async def _conversation_out(
    db: AsyncSession,
    conversation: Conversation,
    *,
    message_limit: int = 100,
    messages: list[Message] | None = None,
) -> ConversationOut:
    if messages is None:
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(desc(Message.id))
            .limit(message_limit)
        )
        messages = list(reversed(result.scalars().all()))
    return ConversationOut(
        id=conversation.id,
        agent_id=conversation.agent_id,
        user_id=conversation.user_id,
        session_id=conversation.session_id,
        source=conversation.source,
        status=conversation.status,
        created_at=conversation.created_at,
        ended_at=conversation.ended_at,
        messages=[MessageOut.model_validate(message) for message in messages],
    )


@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    agent_id: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationOut]:
    agent_ids = await db.execute(select(Agent.id).where(Agent.owner_id == user.id))
    owned = [r[0] for r in agent_ids.all()]
    if not owned:
        return []
    q = (
        select(Conversation)
        .where(Conversation.agent_id.in_(owned))
        .order_by(Conversation.id.desc())
    )
    if agent_id is not None:
        if agent_id not in owned:
            raise HTTPException(status_code=404, detail="Agent not found")
        q = q.where(Conversation.agent_id == agent_id)
    result = await db.execute(q.limit(50))
    conversations = list(result.scalars().all())
    conversation_ids = [conversation.id for conversation in conversations]
    if not conversation_ids:
        return []
    ranked_messages = (
        select(
            Message.id.label("message_id"),
            func.row_number()
            .over(
                partition_by=Message.conversation_id,
                order_by=Message.id.desc(),
            )
            .label("message_rank"),
        )
        .where(Message.conversation_id.in_(conversation_ids))
        .subquery()
    )
    messages_result = await db.execute(
        select(Message)
        .join(ranked_messages, Message.id == ranked_messages.c.message_id)
        .where(ranked_messages.c.message_rank <= 100)
        .order_by(Message.id)
    )
    messages_by_conversation: dict[int, list[Message]] = {
        conversation_id: [] for conversation_id in conversation_ids
    }
    for message in messages_result.scalars().all():
        messages_by_conversation[message.conversation_id].append(message)
    return [
        await _conversation_out(
            db,
            conversation,
            messages=messages_by_conversation[conversation.id],
        )
        for conversation in conversations
    ]


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationOut:
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.agent))
    )
    conversation = result.scalar_one_or_none()
    if not conversation or not conversation.agent or conversation.agent.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return await _conversation_out(db, conversation)


@router.post("/{conversation_id}/end", response_model=ConversationOut)
async def end_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationOut:
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.agent))
    )
    conversation = result.scalar_one_or_none()
    if not conversation or not conversation.agent or conversation.agent.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conversation.status = "ended"
    conversation.ended_at = datetime.now(timezone.utc)
    await db.flush()
    return await _conversation_out(db, conversation)
