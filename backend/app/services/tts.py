from app.core.config import get_settings
from app.services.openai_client import get_openai_client


async def synthesize_speech(
    text: str,
    *,
    voice: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
) -> bytes:
    """Convert text to speech audio (mp3 bytes)."""
    if not text.strip():
        return b""
    settings = get_settings()
    client = get_openai_client(api_key)
    response = await client.audio.speech.create(
        model=model or settings.default_tts_model,
        voice=voice or settings.default_tts_voice,
        input=text,
        response_format="mp3",
    )
    return response.content
