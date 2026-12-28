import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field, computed_field

from app.schemas.common import ApiModel, AwareDatetime, Link, StrictInput
from app.schemas.planner import BusyTime, TaskDraft


class CalendarEvent(BusyTime):
    title: str = Field("Busy", max_length=200)
    place: str = Field("", max_length=200)
    all_day: bool = False
    # Only for events that come from Google, which DOIT can move and cancel.
    id: str = Field("", max_length=1024)
    link: str = Field("", max_length=2000)  # joins the video call
    mine: bool = True  # false: someone else invited the user, so only they can move it
    guests: int = 0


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


# Which list a suggestion is on when one message asked for several things. What the user has to send or open
# themselves is on none: each of those keeps its own button.
GROUPS = {
    "plan_goals": "add", "create_task": "add", "plan_meeting": "add", "update_task": "change",
    "generate_daily_plan": "change", "plan_days": "change", "reschedule_task": "change", "move_meeting": "change",
    "delete_task": "remove", "cancel_meeting": "remove",
}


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

    @computed_field
    def group(self) -> Literal["add", "change", "remove"] | None:
        if self.tool == "plan_meeting" and not (self.preview or {}).get("google"):
            return None  # it opens in the user's own calendar app
        return GROUPS.get(self.tool)  # type: ignore[return-value]


class DecideIn(StrictInput):
    """One confirmation for several suggestions: what stays ticked, and what does not."""

    approve: list[uuid.UUID] = Field([], max_length=20)
    reject: list[uuid.UUID] = Field([], max_length=20)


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
