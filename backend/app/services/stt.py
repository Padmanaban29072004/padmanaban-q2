import io
import tempfile
from pathlib import Path

from app.core.config import get_settings
from app.services.openai_client import get_openai_client


async def transcribe_audio(
    audio_bytes: bytes,
    *,
    filename: str = "audio.webm",
    model: str | None = None,
    api_key: str | None = None,
) -> str:
    """Transcribe audio bytes to text using Whisper."""
    settings = get_settings()
    client = get_openai_client(api_key)
    # OpenAI SDK expects a file-like object with a name
    buffer = io.BytesIO(audio_bytes)
    buffer.name = filename
    result = await client.audio.transcriptions.create(
        model=model or settings.default_stt_model,
        file=buffer,
    )
    return (result.text or "").strip()


async def transcribe_file(
    path: Path,
    *,
    model: str | None = None,
    api_key: str | None = None,
) -> str:
    settings = get_settings()
    client = get_openai_client(api_key)
    with path.open("rb") as f:
        result = await client.audio.transcriptions.create(
            model=model or settings.default_stt_model,
            file=f,
        )
    return (result.text or "").strip()
