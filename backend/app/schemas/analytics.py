from pydantic import BaseModel


class AnalyticsSummary(BaseModel):
    total_sessions: int
    total_messages: int
    avg_latency_ms: float
    error_count: int
    sessions_by_day: list[dict]
    top_agents: list[dict]
