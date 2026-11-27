import asyncio
import hashlib
import json
import time
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as redis

from app.core.config import get_settings

_pool: redis.Redis | None = None
_local_rate_limits: dict[str, tuple[float, int]] = {}
_local_session_locks: dict[str, asyncio.Lock] = {}
_local_session_lock_users: dict[str, int] = {}
SESSION_LOCK_TTL_SECONDS = 300
SESSION_LOCK_RENEWAL_SECONDS = 60
REDIS_OPERATION_TIMEOUT_SECONDS = 10
RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class RateLimitExceeded(Exception):
    pass


class SessionBusy(Exception):
    pass


async def get_redis() -> redis.Redis:
    global _pool
    if _pool is None:
        _pool = redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
            socket_timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
        )
    return _pool


async def close_redis() -> None:
    """Close the shared connection pool on application shutdown."""
    global _pool
    if _pool is None:
        return
    try:
        await _pool.aclose()
    except Exception:  # noqa: BLE001 - shutdown must not raise
        pass
    finally:
        _pool = None


async def cache_session(session_id: str, payload: dict[str, Any], ttl: int = 3600) -> None:
    try:
        client = await get_redis()
        await asyncio.wait_for(
            client.setex(f"voice:session:{session_id}", ttl, json.dumps(payload)),
            timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
        )
    except Exception:
        # Redis is optional for core voice path
        return


async def get_cached_session(session_id: str) -> dict[str, Any] | None:
    try:
        client = await get_redis()
        raw = await asyncio.wait_for(
            client.get(f"voice:session:{session_id}"),
            timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
        )
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    """Use Redis for shared limits and a bounded local fallback for development."""
    try:
        client = await get_redis()
        bucket = await asyncio.wait_for(
            client.eval(
                RATE_LIMIT_SCRIPT,
                1,
                f"voice:rate:{key}",
                window_seconds,
            ),
            timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
        )
        if bucket > limit:
            raise RateLimitExceeded
        return
    except RateLimitExceeded:
        raise
    except Exception as exc:
        if get_settings().environment.lower() in {"production", "prod"}:
            raise RuntimeError("Distributed rate limiting is unavailable") from exc
        now = time.monotonic()
        started, count = _local_rate_limits.get(key, (now, 0))
        if now - started >= window_seconds:
            started, count = now, 0
        count += 1
        if len(_local_rate_limits) > 10_000:
            _local_rate_limits.clear()
        _local_rate_limits[key] = (started, count)
        if count > limit:
            raise RateLimitExceeded


@asynccontextmanager
async def session_lock(session_id: str):
    if not isinstance(session_id, str) or not 1 <= len(session_id) <= 100:
        raise ValueError("Invalid session")
    lock_id = hashlib.sha256(session_id.encode("utf-8")).hexdigest()
    settings = get_settings()
    redis_available = True
    try:
        client = await get_redis()
        lock = client.lock(
            f"voice:lock:{lock_id}",
            timeout=SESSION_LOCK_TTL_SECONDS,
            blocking_timeout=10,
        )
        acquired = await asyncio.wait_for(
            lock.acquire(),
            timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        redis_available = False
        if settings.environment.lower() in {"production", "prod"}:
            raise RuntimeError("Distributed session locking is unavailable") from exc

    if redis_available and acquired:
        owner_task = asyncio.current_task()
        renewal_task = asyncio.create_task(_renew_lock(lock, owner_task))
        try:
            yield
        finally:
            renewal_task.cancel()
            try:
                await renewal_task
            except asyncio.CancelledError:
                pass
            try:
                await asyncio.wait_for(
                    lock.release(),
                    timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
                )
            except Exception:
                pass
        return
    if redis_available:
        raise SessionBusy

    async with _local_session_lock(lock_id):
        yield


async def _renew_lock(lock: Any, owner_task: asyncio.Task | None) -> None:
    while True:
        await asyncio.sleep(SESSION_LOCK_RENEWAL_SECONDS)
        try:
            await asyncio.wait_for(
                lock.extend(SESSION_LOCK_RENEWAL_SECONDS),
                timeout=REDIS_OPERATION_TIMEOUT_SECONDS,
            )
        except Exception:
            if owner_task is not None and not owner_task.done():
                owner_task.cancel()
            return


@asynccontextmanager
async def _local_session_lock(session_id: str):
    lock = _local_session_locks.setdefault(session_id, asyncio.Lock())
    _local_session_lock_users[session_id] = _local_session_lock_users.get(session_id, 0) + 1
    try:
        async with lock:
            yield
    finally:
        users = _local_session_lock_users[session_id] - 1
        if users == 0:
            _local_session_lock_users.pop(session_id, None)
            _local_session_locks.pop(session_id, None)
        else:
            _local_session_lock_users[session_id] = users
