import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ApiModel, AwareDatetime, Link, StrictInput
from app.schemas.planner import BusyTime, TaskDraft


class CalendarEvent(BusyTime):
    title: str = Field("Busy", max_length=200)
    place: str = Field("", max_length=200)
    all_day: bool = False


class MessageIn(StrictInput):
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    client_id: uuid.UUID
    # Sent by the phone app when the user allows it. Used for this message only, never stored as a calendar.
    calendar: list[CalendarEvent] | None = Field(None, max_length=200)


class LinkIn(StrictInput):
    """A web page that was shared from another app, which often sends its title along."""

    url: Link
    title: str = Field("", max_length=500)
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


class ApproveIn(StrictInput):
    """`google` is sent only by the button that says so: DOIT then sends the email or adds the meeting itself.
    Otherwise the user's own app has already done it, and approving records that."""

    google: bool = False
    to: str = Field("", max_length=254)


class DraftEdit(StrictInput):
    tasks: list[TaskDraft] = Field(min_length=1, max_length=12)
    available_minutes: int = Field(ge=10, le=960)
    project: str | None = Field(None, max_length=80)  # None: as it was; empty: no project


class MessageEdit(StrictInput):
    """Corrections to a message about promises, before it is sent."""

    dates: list[AwareDatetime | None] = Field(min_length=1, max_length=20)  # one for each promise, in their order
    message: str | None = Field(None, min_length=1, max_length=2000)  # None: the user did not touch the text
