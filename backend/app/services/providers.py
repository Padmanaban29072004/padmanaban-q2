import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models.agent import Agent
from app.models.credential import Credential

logger = logging.getLogger(__name__)


async def resolve_agent_api_key(
    db: AsyncSession,
    agent: Agent,
    *,
    requested_provider: str | None = None,
) -> str | None:
    provider = (requested_provider or agent.llm_provider or "openai").lower()
    if provider != "openai":
        raise RuntimeError(f"Provider '{provider}' is not supported yet")

    result = await db.execute(
        select(Credential)
        .where(
            Credential.owner_id == agent.owner_id,
            Credential.provider == provider,
        )
        .order_by(Credential.id.desc())
        .limit(1)
    )
    credential = result.scalar_one_or_none()
    if credential:
        try:
            return decrypt_secret(credential.encrypted_value)
        except Exception as exc:  # noqa: BLE001
            logger.exception("credential decrypt failed credential_id=%s", credential.id)
            raise RuntimeError("Configured provider credential is unavailable") from exc
    return get_settings().openai_api_key or None
