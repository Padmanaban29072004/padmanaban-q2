import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal
from app.models.analytics import AnalyticsEvent
from app.models.conversation import Conversation, Message


async def log_event(
    db: AsyncSession,
    *,
    event_type: str,
    agent_id: int | None = None,
    user_id: int | None = None,
    conversation_id: int | None = None,
    value: float | None = None,
    meta: dict | None = None,
) -> None:
    db.add(
        AnalyticsEvent(
            event_type=event_type,
            agent_id=agent_id,
            user_id=user_id,
            conversation_id=conversation_id,
            value=value,
            meta_json=json.dumps(meta or {}),
        )
    )
    await db.flush()


async def log_error_event(
    *,
    agent_id: int | None,
    user_id: int | None,
    stage: str,
    error_code: str,
) -> None:
    """Persist operational failures outside the request transaction."""
    try:
        async with AsyncSessionLocal() as db:
            await log_event(
                db,
                event_type="error",
                agent_id=agent_id,
                user_id=user_id,
                meta={"stage": stage, "error_code": error_code},
            )
            await db.commit()
    except Exception:  # noqa: BLE001
        # Error telemetry must never mask the original request failure.
        return


async def get_summary(db: AsyncSession, user_id: int) -> dict:
    from app.models.agent import Agent

    agent_ids_result = await db.execute(select(Agent.id).where(Agent.owner_id == user_id))
    agent_ids = [row[0] for row in agent_ids_result.all()]
    if not agent_ids:
        return {
            "total_sessions": 0,
            "total_messages": 0,
            "avg_latency_ms": 0.0,
            "error_count": 0,
            "sessions_by_day": [],
            "top_agents": [],
        }

    sessions = await db.execute(
        select(func.count(Conversation.id)).where(Conversation.agent_id.in_(agent_ids))
    )
    total_sessions = sessions.scalar() or 0

    messages = await db.execute(
        select(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.agent_id.in_(agent_ids))
    )
    total_messages = messages.scalar() or 0

    latency = await db.execute(
        select(func.avg(Message.latency_ms))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.agent_id.in_(agent_ids), Message.latency_ms.is_not(None))
    )
    avg_latency = float(latency.scalar() or 0.0)

    errors = await db.execute(
        select(func.count(AnalyticsEvent.id)).where(
            AnalyticsEvent.agent_id.in_(agent_ids),
            AnalyticsEvent.event_type == "error",
        )
    )
    error_count = errors.scalar() or 0

    # Sessions by day (last activity grouping via created_at date)
    by_day_result = await db.execute(
        select(func.date(Conversation.created_at), func.count(Conversation.id))
        .where(Conversation.agent_id.in_(agent_ids))
        .group_by(func.date(Conversation.created_at))
        .order_by(func.date(Conversation.created_at).desc())
        .limit(14)
    )
    sessions_by_day = [
        {"date": str(d), "count": c} for d, c in by_day_result.all() if d is not None
    ]

    top_result = await db.execute(
        select(Agent.id, Agent.name, func.count(Conversation.id).label("sessions"))
        .outerjoin(Conversation, Conversation.agent_id == Agent.id)
        .where(Agent.owner_id == user_id)
        .group_by(Agent.id, Agent.name)
        .order_by(func.count(Conversation.id).desc())
        .limit(5)
    )
    top_agents = [
        {"agent_id": aid, "name": name, "sessions": sessions_count}
        for aid, name, sessions_count in top_result.all()
    ]

    return {
        "total_sessions": total_sessions,
        "total_messages": total_messages,
        "avg_latency_ms": round(avg_latency, 2),
        "error_count": error_count,
        "sessions_by_day": sessions_by_day,
        "top_agents": top_agents,
    }
