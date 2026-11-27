from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    app_name: str = "AI Voice Agent Platform"
    debug: bool = False
    environment: str = Field(default="development", alias="APP_ENV")
    secret_key: str = Field(default="change-me-in-production-use-long-random-string", alias="SECRET_KEY")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    database_url: str = Field(
        default="postgresql+asyncpg://voiceagent:voiceagent@localhost:5432/voiceagent",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    elevenlabs_api_key: str = Field(default="", alias="ELEVENLABS_API_KEY")

    encryption_key: str = Field(
        default="0123456789abcdef0123456789abcdef",
        alias="ENCRYPTION_KEY",
    )
    upload_dir: str = Field(default="uploads", alias="UPLOAD_DIR")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")
    max_audio_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_AUDIO_BYTES")
    max_text_chars: int = Field(default=8000, alias="MAX_TEXT_CHARS")
    max_agent_storage_bytes: int = Field(
        default=100 * 1024 * 1024,
        alias="MAX_AGENT_STORAGE_BYTES",
    )
    max_extracted_document_chars: int = Field(
        default=2_000_000,
        alias="MAX_EXTRACTED_DOCUMENT_CHARS",
    )
    max_document_chunks: int = Field(default=500, alias="MAX_DOCUMENT_CHUNKS")
    max_document_pages: int = Field(default=1000, alias="MAX_DOCUMENT_PAGES")
    max_document_extraction_seconds: int = Field(
        default=30,
        alias="MAX_DOCUMENT_EXTRACTION_SECONDS",
    )
    public_rate_limit: int = Field(default=30, alias="PUBLIC_RATE_LIMIT")
    public_rate_window_seconds: int = Field(default=60, alias="PUBLIC_RATE_WINDOW_SECONDS")
    authenticated_rate_limit: int = Field(default=60, alias="AUTHENTICATED_RATE_LIMIT")
    authenticated_rate_window_seconds: int = Field(
        default=60,
        alias="AUTHENTICATED_RATE_WINDOW_SECONDS",
    )

    default_llm_provider: str = "openai"
    default_llm_model: str = Field(default="gpt-4o-mini", alias="DEFAULT_LLM_MODEL")
    default_stt_model: str = "whisper-1"
    default_tts_model: str = "tts-1"
    default_tts_voice: str = Field(default="alloy", alias="DEFAULT_TTS_VOICE")
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_runtime(self) -> None:
        if self.environment.lower() in {"production", "prod"}:
            if self.secret_key.startswith("change-me") or len(self.secret_key) < 32:
                raise RuntimeError("SECRET_KEY must be a strong production secret")
            if self.encryption_key == "0123456789abcdef0123456789abcdef":
                raise RuntimeError("ENCRYPTION_KEY must be changed in production")
            if self.debug:
                raise RuntimeError("DEBUG must be false in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
