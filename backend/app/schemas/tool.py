from datetime import datetime
import json

from pydantic import BaseModel, Field, field_validator


class ToolOut(BaseModel):
    id: int
    name: str
    display_name: str
    description: str
    parameters_schema: str
    requires_confirmation: bool
    is_builtin: bool
    endpoint_url: str | None
    http_method: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentToolAttach(BaseModel):
    tool_id: int
    enabled: bool = True
    config_json: str = Field(default="{}", max_length=10000)

    @field_validator("config_json")
    @classmethod
    def validate_config_json(cls, value: str) -> str:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("config_json must be valid JSON") from exc
        if not isinstance(parsed, dict):
            raise ValueError("config_json must be a JSON object")
        return value


class AgentToolOut(BaseModel):
    id: int
    agent_id: int
    tool_id: int
    enabled: bool
    config_json: str
    tool: ToolOut | None = None

    model_config = {"from_attributes": True}


class ToolConfirmRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=36)
    approved: bool
    agent_id: int
    conversation_id: int
    session_id: str = Field(min_length=1, max_length=100)
