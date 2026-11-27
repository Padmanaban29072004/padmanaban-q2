from datetime import datetime

from pydantic import BaseModel, Field


class CredentialCreate(BaseModel):
    provider: str = Field(pattern="^openai$")
    label: str = ""
    api_key: str = Field(min_length=8)


class CredentialOut(BaseModel):
    id: int
    provider: str
    label: str
    created_at: datetime
    masked_key: str = "********"

    model_config = {"from_attributes": True}
