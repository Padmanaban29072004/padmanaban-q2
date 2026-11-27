from datetime import datetime

from pydantic import BaseModel


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    latency_ms: float | None
    meta_json: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: int
    agent_id: int
    user_id: int | None
    session_id: str
    source: str
    status: str
    created_at: datetime
    ended_at: datetime | None
    messages: list[MessageOut] = []

    model_config = {"from_attributes": True}
