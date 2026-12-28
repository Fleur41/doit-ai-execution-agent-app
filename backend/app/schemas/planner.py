import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from app.models.enums import Priority
from app.schemas.common import ApiModel, AwareDatetime, StrictInput, Title


class TaskDraft(StrictInput):
    """A task that exists only in a proposal. `ref` links drafts to each other."""

    ref: str = Field(min_length=1, max_length=20)
    title: Title
    description: str = Field("", max_length=1000)
    category: Annotated[str, BeforeValidator(lambda v: v or "General")] = Field("General", max_length=40)
    priority: Priority = Priority.medium
    estimated_minutes: int = Field(ge=5, le=480)
    deadline: AwareDatetime | None = None
    due_words: str = Field("", max_length=100)  # what the deadline was worked out from, to check it before approval
    steps: list[Title] = Field([], max_length=8)
    depends_on: list[str] = Field([], max_length=10)


class BusyTime(StrictInput):
    """Time that is taken, from the calendar on the user's phone."""

    starts_at: AwareDatetime
    ends_at: AwareDatetime


Busy = Annotated[list[BusyTime], Field(max_length=200)]


class PlanRequest(StrictInput):
    busy: Busy = []
    task_ids: list[uuid.UUID] | None = Field(None, max_length=50)
    available_minutes: int | None = Field(None, ge=10, le=960)
    start_at: AwareDatetime | None = None


class RecoverRequest(StrictInput):
    busy: Busy = []
    available_minutes: int | None = Field(None, ge=10, le=960)


class BlockOut(ApiModel):
    id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    kind: str
    status: str = "scheduled"
    title: str
    starts_at: datetime
    ends_at: datetime


class PlanOut(ApiModel):
    id: uuid.UUID
    plan_date: date
    status: str
    available_minutes: int
    reason: str
    warnings: list[str]
    blocks: list[BlockOut]


class DayMark(ApiModel):
    """What a calendar shows about one day. Days with nothing on them are left out."""

    day: date
    planned: int  # tasks in the plan
    due: int  # open tasks with their deadline on this day


class DueOut(ApiModel):
    id: uuid.UUID
    title: str
    status: str
    priority: str
    deadline: datetime


class WeekDay(ApiModel):
    day: date
    blocks: list[BlockOut]  # without the breaks
    due: list[DueOut]


class PlanDay(ApiModel):
    day: date
    active: PlanOut | None
    proposal: PlanOut | None
    missed: list[BlockOut]  # missed work that is not scheduled anywhere yet


class ReviewRequest(StrictInput):
    busy: Busy = []
    weekend: bool = False
    leave_out: list[uuid.UUID] = Field([], max_length=200)


class Slipped(ApiModel):
    id: uuid.UUID
    title: str
    why: Literal["due", "planned"]  # its deadline passed, or its time in the plan did
    at: datetime


class Review(ApiModel):
    """The last seven days, and a suggestion for the coming ones."""

    start: date
    end: date
    finished: list[str]
    completion_rate: float | None
    previous_completion_rate: float | None
    focus_minutes: int
    best_day: date | None
    slipped: list[Slipped]
    open: int
    already_planned: int  # these keep their time
    days: list[date]
    task_ids: list[uuid.UUID]
    blocks: list[BlockOut]
    warnings: list[str]


class WeekPlan(StrictInput):
    """`days` and `task_ids` as the review gave them."""

    busy: Busy = []
    days: list[date] = Field(min_length=1, max_length=7)
    task_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
