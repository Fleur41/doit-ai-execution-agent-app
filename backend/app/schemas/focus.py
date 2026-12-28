import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ApiModel, StrictInput


class FocusStart(StrictInput):
    task_id: uuid.UUID | None = None
    minutes: int | None = Field(None, ge=1, le=180)
    # Omitted: the usual break, and the long one after every fourth session of the day.
    break_minutes: int | None = Field(None, ge=0, le=60)


class FocusFinish(StrictInput):
    complete_task: bool = False
    abandon: bool = False


class BreakIn(StrictInput):
    seconds: int = Field(ge=0, le=3600)


class InterruptionIn(StrictInput):
    reason: str = Field(min_length=1, max_length=120)


class InterruptionOut(ApiModel):
    id: uuid.UUID
    reason: str
    created_at: datetime


class FocusOut(ApiModel):
    id: uuid.UUID
    task_id: uuid.UUID | None
    task_title: str | None
    status: str
    planned_minutes: int
    break_minutes: int
    started_at: datetime
    paused_at: datetime | None
    paused_seconds: int
    ended_at: datetime | None
    focused_seconds: int
    break_seconds: int
    interruptions: list[InterruptionOut]
