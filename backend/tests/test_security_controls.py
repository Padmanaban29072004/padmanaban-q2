import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base
import app.models  # noqa: F401
from app.models.confirmation import ToolConfirmation
from app.api.auth import normalize_email
from app.api.documents import safe_upload_path
from app.schemas.agent import AgentUpdate
from app.schemas.credential import CredentialCreate
from app.services.tools import (
    confirm_and_execute,
    request_confirmation,
    validate_outbound_url,
)
from app.services.redis_client import SessionBusy, session_lock


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/internal",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.2/secret",
        "file:///etc/passwd",
    ],
)
def test_validate_outbound_url_rejects_private_or_unsupported_targets(url: str):
    with pytest.raises(ValueError):
        validate_outbound_url(url)


def test_validate_outbound_url_accepts_public_https_target():
    assert validate_outbound_url("https://api.example.com/v1") == "https://api.example.com/v1"


def test_normalize_email_is_used_for_registration_identity():
    assert normalize_email("  User@Example.COM ") == "user@example.com"


def test_agent_updates_reject_null_required_fields_and_invalid_provider():
    with pytest.raises(ValueError):
        AgentUpdate.model_validate({"name": None})
    with pytest.raises(ValueError):
        AgentUpdate.model_validate({"temperature": 3})
    with pytest.raises(ValueError):
        CredentialCreate(provider="gemini", api_key="not-used")


def test_safe_upload_path_cannot_escape_agent_directory(tmp_path):
    path = safe_upload_path(tmp_path, 11, r"..\..\outside.txt")
    assert path.parent == (tmp_path / "11").resolve()
    assert path.name.endswith("_outside.txt")


def test_validate_outbound_url_rejects_credentials_and_non_default_ports():
    with pytest.raises(ValueError):
        validate_outbound_url("https://user:pass@example.com/")
    with pytest.raises(ValueError):
        validate_outbound_url("https://example.com:8443/")


@pytest.mark.asyncio
async def test_confirmation_is_bound_to_agent_and_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with session_factory() as db:
        pending = await request_confirmation(
            db,
            tool_name="create_reminder",
            tool_call_id="call-1",
            arguments={"title": "Call mom"},
            user_id=7,
            agent_id=11,
            conversation_id=21,
            session_id="session-a",
            source="playground",
        )
        await db.commit()

        rejected = await confirm_and_execute(
            db,
            confirmation_id=pending["confirmation_id"],
            approved=True,
            user_id=7,
            agent_id=12,
            conversation_id=21,
            session_id="session-a",
            source="playground",
        )
        assert rejected["ok"] is False
        assert "scope" in rejected["result"].lower()
    await engine.dispose()


@pytest.mark.asyncio
async def test_production_session_lock_fails_closed_when_redis_is_unavailable(monkeypatch):
    class ProductionSettings:
        environment = "production"

    async def unavailable_redis():
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr("app.services.redis_client.get_redis", unavailable_redis)
    monkeypatch.setattr("app.services.redis_client.get_settings", lambda: ProductionSettings())

    with pytest.raises(RuntimeError, match="session locking"):
        async with session_lock("production-session"):
            pass


@pytest.mark.asyncio
async def test_session_lock_does_not_mask_handler_errors(monkeypatch):
    class DevelopmentSettings:
        environment = "development"

    class FakeLock:
        async def acquire(self):
            return True

        async def extend(self, seconds):
            return True

        async def release(self):
            return True

    class FakeRedis:
        def lock(self, *args, **kwargs):
            return FakeLock()

    async def available_redis():
        return FakeRedis()

    monkeypatch.setattr("app.services.redis_client.get_redis", available_redis)
    monkeypatch.setattr("app.services.redis_client.get_settings", lambda: DevelopmentSettings())

    with pytest.raises(ValueError, match="handler failed"):
        async with session_lock("error-session"):
            raise ValueError("handler failed")


@pytest.mark.asyncio
async def test_session_lock_reports_busy_redis_lock(monkeypatch):
    class DevelopmentSettings:
        environment = "development"

    class FakeLock:
        async def acquire(self):
            return False

    class FakeRedis:
        def lock(self, *args, **kwargs):
            return FakeLock()

    async def available_redis():
        return FakeRedis()

    monkeypatch.setattr("app.services.redis_client.get_redis", available_redis)
    monkeypatch.setattr("app.services.redis_client.get_settings", lambda: DevelopmentSettings())

    with pytest.raises(SessionBusy):
        async with session_lock("busy-session"):
            pass
