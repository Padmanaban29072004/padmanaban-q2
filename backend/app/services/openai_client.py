import asyncio
import hashlib
from collections import OrderedDict

from openai import AsyncOpenAI

from app.core.config import get_settings

# Reusing clients keeps a single HTTP connection pool per key instead of
# creating (and leaking) a fresh pool on every LLM/STT/TTS/embedding call.
_MAX_CACHED_CLIENTS = 32
_clients: OrderedDict[str, AsyncOpenAI] = OrderedDict()


def _cache_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


async def _close_client(client: AsyncOpenAI) -> None:
    try:
        await client.close()
    except Exception:  # noqa: BLE001 - shutdown must not raise
        return


def _evict_oldest() -> None:
    _, stale = _clients.popitem(last=False)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(_close_client(stale))


def get_openai_client(api_key: str | None = None) -> AsyncOpenAI:
    settings = get_settings()
    key = api_key or settings.openai_api_key
    if not key:
        raise RuntimeError("OpenAI API key not configured")
    cache_key = _cache_key(key)
    client = _clients.get(cache_key)
    if client is not None:
        _clients.move_to_end(cache_key)
        return client
    if len(_clients) >= _MAX_CACHED_CLIENTS:
        _evict_oldest()
    client = AsyncOpenAI(api_key=key, timeout=120.0, max_retries=1)
    _clients[cache_key] = client
    return client


async def close_openai_clients() -> None:
    """Release every pooled HTTP connection on application shutdown."""
    clients = list(_clients.values())
    _clients.clear()
    for client in clients:
        await _close_client(client)
