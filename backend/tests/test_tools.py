import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.db.session import Base
from app.core.security import encrypt_secret
from app.models.agent import Agent
from app.models.credential import Credential
from app.models.conversation import Conversation, Message
from app.services.providers import resolve_agent_api_key
from app.services.voice import handle_tool_confirmation, load_history
from app.services.tools import (
    confirm_and_execute,
    execute_tool,
    request_confirmation,
    safe_eval_arithmetic,
    validate_tool_arguments,
)


def test_safe_eval_arithmetic():
    assert safe_eval_arithmetic("2 + 2 * 3") == "8"
    assert "Error" in safe_eval_arithmetic("import os")
    assert "Error" in safe_eval_arithmetic("10**999999999")


def test_validate_tool_arguments_rejects_invalid_builtin_arguments():
    with pytest.raises(ValueError):
        validate_tool_arguments("create_reminder", {})
    with pytest.raises(ValueError):
        validate_tool_arguments("calculator", {"expression": 4})


@pytest.mark.asyncio
async def test_provider_resolution_uses_latest_owner_credential(db: AsyncSession):
    agent = Agent(owner_id=7, name="Test agent")
    db.add(agent)
    await db.flush()
    db.add(
        Credential(
            owner_id=7,
            provider="openai",
            label="personal",
            encrypted_value=encrypt_secret("stored-key"),
        )
    )
    await db.commit()

    assert await resolve_agent_api_key(db, agent) == "stored-key"


@pytest.mark.asyncio
async def test_load_history_preserves_tool_call_metadata(db: AsyncSession):
    conversation = Conversation(agent_id=1, user_id=1, session_id="s", source="playground")
    db.add(conversation)
    await db.flush()
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content="",
            meta_json=(
                '{"tool_calls":[{"id":"call-1","type":"function",'
                '"function":{"name":"calculator","arguments":"{}"}}]}'
            ),
        )
    )
    db.add(
        Message(
            conversation_id=conversation.id,
            role="tool",
            content='{"ok": true}',
            meta_json='{"tool_call_id":"call-1"}',
        )
    )
    await db.commit()

    history = await load_history(db, conversation.id)
    assert history[0]["tool_calls"][0]["id"] == "call-1"
    assert history[1]["tool_call_id"] == "call-1"


@pytest.mark.asyncio
async def test_get_current_time():
    result = await execute_tool("get_current_time", {})
    assert result["ok"] is True
    assert "T" in result["result"]


@pytest.mark.asyncio
async def test_calculator():
    result = await execute_tool("calculator", {"expression": "10 / 2"})
    assert result["ok"] is True
    assert result["result"] == "5.0"


@pytest.mark.asyncio
async def test_confirmation_flow(db: AsyncSession):
    pending = await request_confirmation(
        db,
        tool_name="create_reminder",
        tool_call_id="call-1",
        arguments={"title": "Call mom", "when": "tomorrow"},
        user_id=1,
        agent_id=1,
        conversation_id=1,
        session_id="session-a",
        source="playground",
    )
    await db.commit()
    assert pending["needs_confirmation"] is True
    cid = pending["confirmation_id"]
    cancelled = await confirm_and_execute(
        db,
        confirmation_id=cid,
        approved=False,
        user_id=1,
        agent_id=1,
        conversation_id=1,
        session_id="session-a",
        source="playground",
    )
    assert cancelled["ok"] is False

    pending2 = await request_confirmation(
        db,
        tool_name="create_reminder",
        tool_call_id="call-2",
        arguments={"title": "Call mom"},
        user_id=1,
        agent_id=1,
        conversation_id=1,
        session_id="session-a",
        source="playground",
    )
    await db.commit()
    approved = await confirm_and_execute(
        db,
        confirmation_id=pending2["confirmation_id"],
        approved=True,
        user_id=1,
        agent_id=1,
        conversation_id=1,
        session_id="session-a",
        source="playground",
    )
    assert approved["ok"] is True
    assert approved["result"]["title"] == "Call mom"
    replay = await confirm_and_execute(
        db,
        confirmation_id=pending2["confirmation_id"],
        approved=True,
        user_id=1,
        agent_id=1,
        conversation_id=1,
        session_id="session-a",
        source="playground",
    )
    assert replay["ok"] is False


@pytest.mark.asyncio
async def test_confirmation_continuation_preserves_tool_call_context(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    agent = Agent(owner_id=1, name="Confirmation agent")
    db.add(agent)
    await db.flush()
    conversation = Conversation(
        agent_id=agent.id,
        user_id=1,
        session_id="confirmation-session",
        source="playground",
    )
    db.add(conversation)
    await db.flush()
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content="",
            meta_json=(
                '{"tool_calls":[{"id":"call-42","type":"function",'
                '"function":{"name":"create_reminder","arguments":"{\\"title\\":\\"Call mom\\"}"}}]}'
            ),
        )
    )
    pending = await request_confirmation(
        db,
        tool_name="create_reminder",
        tool_call_id="call-42",
        arguments={"title": "Call mom"},
        user_id=1,
        agent_id=agent.id,
        conversation_id=conversation.id,
        session_id="confirmation-session",
        source="playground",
    )
    await db.flush()

    captured: list[list[dict]] = []

    async def fake_chat_completion(messages, **kwargs):
        captured.append(messages)
        return {"content": "Reminder created."}

    async def fake_speech(*args, **kwargs):
        return b""

    monkeypatch.setattr("app.services.voice.chat_completion", fake_chat_completion)
    monkeypatch.setattr("app.services.voice.synthesize_speech", fake_speech)

    result = await handle_tool_confirmation(
        db,
        agent_id=agent.id,
        session_id="confirmation-session",
        confirmation_id=pending["confirmation_id"],
        approved=True,
        user_id=1,
        source="playground",
        api_key="test-key",
    )

    assert result["reply_text"] == "Reminder created."
    assert captured
    messages = captured[0]
    assert any(message.get("tool_calls") for message in messages if message["role"] == "assistant")
    assert any(
        message["role"] == "tool" and message["tool_call_id"] == "call-42"
        for message in messages
    )


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with session_factory() as session:
        yield session
    await engine.dispose()
