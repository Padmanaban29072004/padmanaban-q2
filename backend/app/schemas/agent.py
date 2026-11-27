from datetime import datetime

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Provider = Literal["openai"]


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=4000)
    personality: str = Field(default="", max_length=4000)
    system_prompt: str = Field(
        default="You are a helpful voice assistant.", min_length=1, max_length=12000
    )
    llm_provider: Provider = "openai"
    llm_model: str = Field(default="gpt-4o-mini", min_length=1, max_length=100)
    temperature: float = Field(default=0.7, ge=0, le=2)
    tts_voice: str = Field(default="alloy", min_length=1, max_length=50)
    tts_model: str = Field(default="tts-1", min_length=1, max_length=50)
    stt_model: str = Field(default="whisper-1", min_length=1, max_length=50)


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    personality: str | None = Field(default=None, max_length=4000)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=12000)
    llm_provider: Provider | None = None
    llm_model: str | None = Field(default=None, min_length=1, max_length=100)
    temperature: float | None = Field(default=None, ge=0, le=2)
    tts_voice: str | None = Field(default=None, min_length=1, max_length=50)
    tts_model: str | None = Field(default=None, min_length=1, max_length=50)
    stt_model: str | None = Field(default=None, min_length=1, max_length=50)
    is_published: bool | None = None
    is_available: bool | None = None

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class AgentOut(BaseModel):
    id: int
    owner_id: int
    name: str
    description: str
    personality: str
    system_prompt: str
    llm_provider: str
    llm_model: str
    temperature: float
    tts_voice: str
    tts_model: str
    stt_model: str
    is_published: bool
    public_slug: str | None
    is_available: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgentPublicOut(BaseModel):
    id: int
    name: str
    description: str
    personality: str
    tts_voice: str
    public_slug: str | None
    is_available: bool

    model_config = {"from_attributes": True}
