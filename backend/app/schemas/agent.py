import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ApiModel, StrictInput
from app.schemas.planner import TaskDraft


class MessageIn(StrictInput):
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    client_id: uuid.UUID


class ExecutionOut(ApiModel):
    id: uuid.UUID
    tool: str
    summary: str
    destructive: bool
    status: str
    preview: dict[str, Any] | None
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime


class MessageOut(ApiModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    engine: str | None
    created_at: datetime
    executions: list[ExecutionOut]


class ConversationOut(ApiModel):
    id: uuid.UUID
    title: str
    updated_at: datetime


class DraftEdit(StrictInput):
    tasks: list[TaskDraft] = Field(min_length=1, max_length=12)
    available_minutes: int = Field(ge=10, le=960)
