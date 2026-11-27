import base64
from datetime import datetime, timezone
import json
import time
import uuid
from functools import wraps
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.agent import Agent
from app.models.confirmation import ToolConfirmation
from app.models.conversation import Conversation, Message
from app.core.config import get_settings
from app.models.tool import AgentTool
from app.services import analytics as analytics_service
from app.services.llm import chat_completion, parse_tool_arguments
from app.services.rag import retrieve_context
from app.services.stt import transcribe_audio
from app.services.tts import synthesize_speech
from app.services.redis_client import cache_session, session_lock
from app.services.providers import resolve_agent_api_key
from app.services.tools import (
    confirm_and_execute,
    execute_tool,
    request_confirmation,
    tools_to_openai_schema,
    validate_tool_arguments,
)


async def synthesize_safely(
    text: str,
    *,
    agent: Agent,
    user_id: int | None,
    api_key: str | None,
) -> bytes:
    """Speak a reply, degrading to text-only output if speech synthesis fails.

    A TTS outage must not discard a completed conversation turn, so the failure
    is recorded for analytics and an empty audio payload is returned.
    """
    try:
        return await synthesize_speech(
            text, voice=agent.tts_voice, model=agent.tts_model, api_key=api_key
        )
    except Exception as exc:  # noqa: BLE001
        await analytics_service.log_error_event(
            agent_id=agent.id,
            user_id=user_id,
            stage="tts",
            error_code=type(exc).__name__,
        )
        return b""


async def get_agent_with_tools(db: AsyncSession, agent_id: int) -> Agent | None:
    result = await db.execute(
        select(Agent)
        .where(Agent.id == agent_id)
        .options(selectinload(Agent.agent_tools).selectinload(AgentTool.tool))
    )
    return result.scalar_one_or_none()


def build_system_prompt(agent: Agent, rag_chunks: list[str]) -> str:
    parts = [agent.system_prompt or "You are a helpful voice assistant."]
    if agent.personality:
        parts.append(f"Personality: {agent.personality}")
    parts.append(
        "You are speaking via voice. Keep answers concise and conversational "
        "(prefer short paragraphs suitable for speech)."
    )
    if rag_chunks:
        context = "\n\n".join(f"- {c}" for c in rag_chunks)
        parts.append(f"Relevant knowledge base context:\n{context}")
    return "\n\n".join(parts)


async def ensure_conversation(
    db: AsyncSession,
    *,
    agent_id: int,
    session_id: str,
    user_id: int | None,
    source: str,
) -> Conversation:
    if not session_id or len(session_id) > 100:
        raise ValueError("Invalid session")
    if source not in {"playground", "public"}:
        raise ValueError("Invalid session source")
    result = await db.execute(
        select(Conversation).where(
            Conversation.session_id == session_id,
            Conversation.agent_id == agent_id,
        )
    )
    conversation = result.scalar_one_or_none()
    if conversation:
        if (
            conversation.user_id != user_id
            or conversation.source != source
        ):
            raise ValueError("Session does not belong to this caller")
        if conversation.status != "active":
            raise ValueError("Session has ended")
        return conversation
    conversation = Conversation(
        agent_id=agent_id,
        user_id=user_id,
        session_id=session_id,
        source=source,
        status="active",
    )
    db.add(conversation)
    await db.flush()
    await analytics_service.log_event(
        db,
        event_type="session_start",
        agent_id=agent_id,
        user_id=user_id,
        conversation_id=conversation.id,
    )
    await cache_session(
        session_id,
        {"conversation_id": conversation.id, "agent_id": agent_id, "source": source},
    )
    return conversation


async def load_history(db: AsyncSession, conversation_id: int, limit: int = 20) -> list[dict[str, Any]]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc())
        .limit(limit)
    )
    messages = list(reversed(result.scalars().all()))
    parsed_messages: list[dict[str, Any]] = []
    for m in messages:
        if m.role in {"user", "assistant", "system", "tool"}:
            item: dict[str, Any] = {"role": m.role, "content": m.content}
            try:
                metadata = json.loads(m.meta_json or "{}")
            except json.JSONDecodeError:
                metadata = {}
            if m.role == "assistant" and metadata.get("tool_calls"):
                item["tool_calls"] = metadata["tool_calls"]
            if m.role == "assistant" and metadata.get("confirmation"):
                continue
            if m.role == "tool" and metadata.get("tool_call_id"):
                item["tool_call_id"] = metadata["tool_call_id"]
            parsed_messages.append(item)

    completed_tool_call_ids = {
        item["tool_call_id"]
        for item in parsed_messages
        if item["role"] == "tool" and item.get("tool_call_id")
    }
    valid_tool_call_ids: set[str] = set()
    for index, item in enumerate(parsed_messages):
        if item["role"] != "assistant" or not item.get("tool_calls"):
            continue
        tool_call_ids = [tool_call["id"] for tool_call in item["tool_calls"]]
        following = parsed_messages[index + 1 : index + 1 + len(tool_call_ids)]
        if (
            len(following) == len(tool_call_ids)
            and all(message["role"] == "tool" for message in following)
            and {message.get("tool_call_id") for message in following}
            == set(tool_call_ids)
            and set(tool_call_ids).issubset(completed_tool_call_ids)
        ):
            valid_tool_call_ids.update(tool_call_ids)

    history: list[dict[str, Any]] = []
    for item in parsed_messages:
        if item["role"] == "assistant" and item.get("tool_calls"):
            if not all(tool_call["id"] in valid_tool_call_ids for tool_call in item["tool_calls"]):
                continue
        if item["role"] == "tool" and item.get("tool_call_id") not in valid_tool_call_ids:
            continue
        history.append(item)
    return history


async def process_user_turn(
    db: AsyncSession,
    *,
    agent: Agent,
    conversation: Conversation,
    user_text: str,
    api_key: str | None = None,
    source: str = "playground",
) -> dict[str, Any]:
    pending_result = await db.execute(
        select(ToolConfirmation.id).where(
            ToolConfirmation.conversation_id == conversation.id,
            ToolConfirmation.consumed_at.is_(None),
            ToolConfirmation.expires_at > datetime.now(timezone.utc),
        )
    )
    if pending_result.scalar_one_or_none() is not None:
        raise ValueError("A tool confirmation is pending")
    started = time.perf_counter()
    db.add(Message(conversation_id=conversation.id, role="user", content=user_text))
    await db.flush()

    rag_chunks = await retrieve_context(db, agent.id, user_text, api_key=api_key)
    system_prompt = build_system_prompt(agent, rag_chunks)
    history = await load_history(db, conversation.id)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}, *history]

    enabled_tools = [
        at.tool
        for at in agent.agent_tools
        if at.enabled
        and at.tool
        and not (source == "public" and at.tool.requires_confirmation)
    ]
    openai_tools = tools_to_openai_schema(enabled_tools) if enabled_tools else None

    confirmation_payload = None
    tool_results: list[dict[str, Any]] = []

    llm_result = await chat_completion(
        messages,
        model=agent.llm_model,
        temperature=agent.temperature,
        tools=openai_tools,
        api_key=api_key,
    )

    # Handle tool calls (max 3 rounds)
    rounds = 0
    while llm_result.get("tool_calls") and rounds < 3:
        rounds += 1
        assistant_tool_msg = {
            "role": "assistant",
            "content": llm_result.get("content") or "",
            "tool_calls": [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                }
                for tc in llm_result["tool_calls"]
            ],
        }
        messages.append(assistant_tool_msg)
        db.add(
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content=llm_result.get("content") or "",
                meta_json=json.dumps({"tool_calls": assistant_tool_msg["tool_calls"]}),
            )
        )

        for tc in llm_result["tool_calls"]:
            args = parse_tool_arguments(tc["arguments"])
            tool_meta = next((t for t in enabled_tools if t.name == tc["name"]), None)
            if tool_meta is None:
                result = {"ok": False, "result": "Tool is not enabled for this agent"}
                tool_results.append({"name": tc["name"], "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result),
                    }
                )
                db.add(
                    Message(
                        conversation_id=conversation.id,
                        role="tool",
                        content=json.dumps(result),
                        meta_json=json.dumps({"tool_call_id": tc["id"]}),
                    )
                )
                continue
            try:
                validate_tool_arguments(tc["name"], args)
            except ValueError as exc:
                result = {"ok": False, "result": "Invalid tool arguments"}
                tool_results.append({"name": tc["name"], "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result),
                    }
                )
                db.add(
                    Message(
                        conversation_id=conversation.id,
                        role="tool",
                        content=json.dumps(result),
                        meta_json=json.dumps(
                            {
                                "tool_call_id": tc["id"],
                                "error_code": type(exc).__name__,
                            }
                        ),
                    )
                )
                continue
            if tool_meta and tool_meta.requires_confirmation:
                confirmation_payload = await request_confirmation(
                    db,
                    tool_name=tc["name"],
                    tool_call_id=tc["id"],
                    arguments=args,
                    user_id=conversation.user_id,
                    agent_id=agent.id,
                    conversation_id=conversation.id,
                    session_id=conversation.session_id,
                    source=source,
                )
                latency_ms = (time.perf_counter() - started) * 1000
                reply = confirmation_payload["message"]
                db.add(
                    Message(
                        conversation_id=conversation.id,
                        role="assistant",
                        content=reply,
                        latency_ms=latency_ms,
                        meta_json=json.dumps({"confirmation": confirmation_payload}),
                    )
                )
                await db.flush()
                audio = await synthesize_safely(
                    reply,
                    agent=agent,
                    user_id=conversation.user_id,
                    api_key=api_key,
                )
                return {
                    "transcript_user": user_text,
                    "reply_text": reply,
                    "audio_base64": base64.b64encode(audio).decode() if audio else "",
                    "audio_format": "mp3",
                    "latency_ms": latency_ms,
                    "needs_confirmation": True,
                    "confirmation": confirmation_payload,
                    "rag_chunks_used": len(rag_chunks),
                    "tool_results": tool_results,
                }

            result = await execute_tool(tc["name"], args)
            tool_results.append({"name": tc["name"], "result": result})
            tool_content = json.dumps(result)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": tool_content})
            db.add(
                Message(
                    conversation_id=conversation.id,
                    role="tool",
                    content=tool_content,
                        meta_json=json.dumps(
                            {"tool": tc["name"], "tool_call_id": tc["id"]}
                        ),
                )
            )

        llm_result = await chat_completion(
            messages,
            model=agent.llm_model,
            temperature=agent.temperature,
            tools=openai_tools,
            api_key=api_key,
        )

    reply = llm_result.get("content") or "I'm sorry, I didn't catch that."
    latency_ms = (time.perf_counter() - started) * 1000
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            latency_ms=latency_ms,
            meta_json=json.dumps({"tool_results": tool_results, "rag": len(rag_chunks)}),
        )
    )
    await analytics_service.log_event(
        db,
        event_type="turn",
        agent_id=agent.id,
        user_id=conversation.user_id,
        conversation_id=conversation.id,
        value=latency_ms,
    )
    await db.flush()

    audio = await synthesize_safely(
        reply,
        agent=agent,
        user_id=conversation.user_id,
        api_key=api_key,
    )
    return {
        "transcript_user": user_text,
        "reply_text": reply,
        "audio_base64": base64.b64encode(audio).decode() if audio else "",
        "audio_format": "mp3",
        "latency_ms": latency_ms,
        "needs_confirmation": False,
        "confirmation": None,
        "rag_chunks_used": len(rag_chunks),
        "tool_results": tool_results,
    }


def session_locked(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        session_id = kwargs["session_id"]
        if not isinstance(session_id, str) or not 1 <= len(session_id) <= 100:
            raise ValueError("Invalid session")
        async with session_lock(session_id):
            return await func(*args, **kwargs)

    return wrapper


@session_locked
async def handle_audio_turn(
    db: AsyncSession,
    *,
    agent_id: int,
    session_id: str,
    audio_bytes: bytes,
    filename: str = "audio.webm",
    user_id: int | None = None,
    source: str = "playground",
    api_key: str | None = None,
) -> dict[str, Any]:
    if len(audio_bytes) > get_settings().max_audio_bytes:
        raise ValueError("Audio input is too large")
    agent = await get_agent_with_tools(db, agent_id)
    if not agent:
        raise ValueError("Agent not found")
    api_key = api_key or await resolve_agent_api_key(db, agent)
    conversation = await ensure_conversation(
        db, agent_id=agent_id, session_id=session_id, user_id=user_id, source=source
    )
    try:
        user_text = await transcribe_audio(
            audio_bytes, filename=filename, model=agent.stt_model, api_key=api_key
        )
        if len(user_text) > get_settings().max_text_chars:
            raise ValueError("Transcription is too large")
    except Exception as exc:  # noqa: BLE001
        await analytics_service.log_error_event(
            agent_id=agent_id,
            user_id=user_id,
            stage="stt",
            error_code=type(exc).__name__,
        )
        raise

    if not user_text:
        return {
            "transcript_user": "",
            "reply_text": "I didn't hear anything. Please try again.",
            "audio_base64": "",
            "audio_format": "mp3",
            "latency_ms": 0,
            "needs_confirmation": False,
            "confirmation": None,
            "rag_chunks_used": 0,
            "tool_results": [],
        }

    return await process_user_turn(
        db,
        agent=agent,
        conversation=conversation,
        user_text=user_text,
        api_key=api_key,
        source=source,
    )


@session_locked
async def handle_text_turn(
    db: AsyncSession,
    *,
    agent_id: int,
    session_id: str,
    text: str,
    user_id: int | None = None,
    source: str = "playground",
    api_key: str | None = None,
) -> dict[str, Any]:
    if not text.strip():
        raise ValueError("Text input is empty")
    if len(text) > get_settings().max_text_chars:
        raise ValueError("Text input is too large")
    agent = await get_agent_with_tools(db, agent_id)
    if not agent:
        raise ValueError("Agent not found")
    api_key = api_key or await resolve_agent_api_key(db, agent)
    conversation = await ensure_conversation(
        db, agent_id=agent_id, session_id=session_id, user_id=user_id, source=source
    )
    return await process_user_turn(
        db,
        agent=agent,
        conversation=conversation,
        user_text=text,
        api_key=api_key,
        source=source,
    )


@session_locked
async def handle_tool_confirmation(
    db: AsyncSession,
    *,
    agent_id: int,
    session_id: str,
    confirmation_id: str,
    approved: bool,
    user_id: int | None = None,
    source: str = "playground",
    api_key: str | None = None,
) -> dict[str, Any]:
    agent = await get_agent_with_tools(db, agent_id)
    if not agent:
        raise ValueError("Agent not found")
    pending = await db.get(ToolConfirmation, confirmation_id)
    if pending is None:
        raise ValueError("Invalid confirmation")
    now = datetime.now(timezone.utc)
    expires_at = pending.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if pending.consumed_at is not None or expires_at <= now:
        raise ValueError("Invalid confirmation")
    if (
        pending.user_id != user_id
        or pending.agent_id != agent_id
        or pending.session_id != session_id
        or pending.source != source
    ):
        raise ValueError("Invalid confirmation")
    conversation = await db.get(Conversation, pending.conversation_id)
    if (
        conversation is None
        or conversation.status != "active"
        or conversation.agent_id != agent_id
        or conversation.user_id != user_id
    ):
        raise ValueError("Invalid confirmation")
    api_key = api_key or await resolve_agent_api_key(db, agent)
    result = await confirm_and_execute(
        db,
        confirmation_id=confirmation_id,
        approved=approved,
        user_id=user_id,
        agent_id=agent_id,
        conversation_id=conversation.id,
        session_id=session_id,
        source=source,
    )
    invalid_confirmation_results = {
        "Confirmation expired or not found",
        "Confirmation expired or already used",
        "Confirmation scope does not match this session",
    }
    if (
        not result.get("ok")
        and isinstance(result.get("result"), str)
        and result.get("result") in invalid_confirmation_results
    ):
        raise ValueError("Invalid confirmation")
    result_value = result.get("result")
    confirmation_was_consumed = not (
        isinstance(result_value, str)
        and result_value
        in invalid_confirmation_results
    )
    if pending and confirmation_was_consumed:
        db.add(
            Message(
                conversation_id=conversation.id,
                role="tool",
                content=json.dumps(result),
                meta_json=json.dumps({"tool_call_id": pending.tool_call_id}),
            )
        )
        await db.commit()
    if approved and result.get("ok"):
        follow_up = f"Action completed: {json.dumps(result.get('result'))}"
    else:
        follow_up = f"Action was not completed: {result.get('result')}"

    started = time.perf_counter()
    history = await load_history(db, conversation.id)
    messages = [
        {
            "role": "system",
            "content": build_system_prompt(agent, []),
        },
        *history,
        {
            "role": "user",
            "content": f"Briefly tell the user the outcome of their requested action: {follow_up}",
        },
    ]
    try:
        llm_result = await chat_completion(
            messages, model=agent.llm_model, temperature=agent.temperature, api_key=api_key
        )
    except Exception as exc:  # noqa: BLE001
        await analytics_service.log_error_event(
            agent_id=agent_id,
            user_id=user_id,
            stage="confirmation_followup",
            error_code=type(exc).__name__,
        )
        llm_result = {}
    reply = llm_result.get("content") or follow_up
    latency_ms = (time.perf_counter() - started) * 1000
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            latency_ms=latency_ms,
            meta_json=json.dumps({"confirmation_result": result}),
        )
    )
    await db.flush()
    try:
        audio = await synthesize_speech(
            reply,
            voice=agent.tts_voice,
            model=agent.tts_model,
            api_key=api_key,
        )
    except Exception as exc:  # noqa: BLE001
        await analytics_service.log_error_event(
            agent_id=agent_id,
            user_id=user_id,
            stage="confirmation_tts",
            error_code=type(exc).__name__,
        )
        audio = b""
    return {
        "transcript_user": "",
        "reply_text": reply,
        "audio_base64": base64.b64encode(audio).decode() if audio else "",
        "audio_format": "mp3",
        "latency_ms": latency_ms,
        "needs_confirmation": False,
        "confirmation": None,
        "tool_results": [result],
        "rag_chunks_used": 0,
    }


def new_session_id() -> str:
    return str(uuid.uuid4())
