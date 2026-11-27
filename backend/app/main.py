import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from app.api import agents, analytics, auth, conversations, credentials, documents, tools, voice
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal, engine
from app.models import *  # noqa: F401,F403 — register models
from app.models.tool import Tool
from app.services.openai_client import close_openai_clients
from app.services.redis_client import close_redis
from app.services.tools import BUILTIN_TOOLS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
settings = get_settings()


async def seed_builtin_tools() -> None:
    async with AsyncSessionLocal() as db:
        for item in BUILTIN_TOOLS:
            existing = await db.execute(select(Tool).where(Tool.name == item["name"]))
            if existing.scalar_one_or_none():
                continue
            db.add(
                Tool(
                    name=item["name"],
                    display_name=item["display_name"],
                    description=item["description"],
                    parameters_schema=item["parameters_schema"],
                    requires_confirmation=item["requires_confirmation"],
                    is_builtin=True,
                )
            )
        await db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.validate_runtime()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    await seed_builtin_tools()
    logger.info("Database ready, builtin tools seeded; migrations must run before startup")
    try:
        yield
    finally:
        # Release pooled provider/queue connections before the process exits.
        await close_openai_clients()
        await close_redis()
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def reject_oversized_requests(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and request.method in {"POST", "PUT", "PATCH"}:
        try:
            request_size = int(content_length)
        except ValueError:
            request_size = 0
        # Multipart framing and form fields add a small amount of overhead.
        max_request_size = max(settings.max_upload_bytes, settings.max_audio_bytes) + 1_048_576
        if request_size > max_request_size:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body is too large"},
            )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(agents.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(tools.router, prefix="/api")
app.include_router(voice.router, prefix="/api")
app.include_router(conversations.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(credentials.router, prefix="/api")


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "app": settings.app_name}
