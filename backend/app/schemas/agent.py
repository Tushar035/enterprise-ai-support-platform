
from uuid import UUID

from pydantic import BaseModel


class AgentWorkloadItem(BaseModel):
    agent_id: UUID
    agent_name: str
    total_assigned: int
    open_tickets: int
    in_progress_tickets: int


class AgentWorkloadResponse(BaseModel):
    items: list[AgentWorkloadItem]
    total_agents: int
