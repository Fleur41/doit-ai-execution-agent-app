"""What a backup may contain. Someone can have changed the file, so everything in it is checked like any other input."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.models.enums import BlockKind, BlockStatus, Color, FocusStatus, MessageRole, Priority, TaskSource, TaskStatus
from app.schemas.common import ApiModel, AwareDatetime, MaybeLink
from app.schemas.tasks import Minutes, Repeat


def _sensible(value: date) -> date:
    if not 2000 <= value.year <= 2200:
        raise ValueError("must be between 2000 and 2200")
    return value


def _storable(value: Any) -> Any:
    return value.replace("\0", "") if isinstance(value, str) else value


Moment = Annotated[AwareDatetime, AfterValidator(_sensible)]
Day = Annotated[date, AfterValidator(_sensible)]
Count = Annotated[int, Field(ge=0, le=2_000_000_000)]


def _text(longest: int, shortest: int = 0) -> Any:
    return Annotated[str, BeforeValidator(_storable), StringConstraints(min_length=shortest, max_length=longest)]


Line = _text(200, 1)
Long = _text(1_000_000)


class Saved(BaseModel):
    """Fields that this version does not know are ignored."""

    model_config = ConfigDict(extra="ignore")


class Row(Saved):
    id: uuid.UUID
    created_at: Moment


class SavedProject(Row):
    name: _text(80, 1)
    color: Color
    deadline: Moment | None = None


class SavedStep(Saved):
    position: Count
    title: Line
    is_done: bool = False


class SavedTask(Row):
    title: Line
    description: Long = ""
    category: _text(40, 1) = "General"
    status: TaskStatus
    priority: Priority
    source: TaskSource = TaskSource.manual
    estimated_minutes: Minutes
    deadline: Moment | None = None
    remind_at: Moment | None = None
    completed_at: Moment | None = None
    repeat: Repeat = None
    link: MaybeLink = None
    starred: bool = False
    done_days: list[Day] = Field([], max_length=100)
    output: Long = ""
    project_id: uuid.UUID | None = None
    previous_id: uuid.UUID | None = None
    steps: list[SavedStep] = Field([], max_length=100)
    depends_on: list[uuid.UUID] = Field([], max_length=100)


class SavedBlock(Saved):
    task_id: uuid.UUID | None = None
    kind: BlockKind
    status: BlockStatus
    starts_at: Moment
    ends_at: Moment


class SavedPlan(Row):
    plan_date: Day
    status: str
    available_minutes: Count
    reason: Long = ""
    warnings: list[Long] = []
    blocks: list[SavedBlock] = []


class SavedInterruption(Saved):
    created_at: Moment
    reason: _text(120)


class SavedFocus(Row):
    task_id: uuid.UUID | None = None
    status: FocusStatus
    planned_minutes: int = Field(ge=1, le=180)
    break_minutes: int = Field(ge=0, le=180)
    started_at: Moment
    paused_seconds: Count = 0
    ended_at: Moment | None = None
    focused_seconds: Count = 0
    break_seconds: Count = 0
    interruptions: list[SavedInterruption] = []


class SavedDay(Saved):
    day: Day
    tasks_completed: Count
    tasks_planned: Count
    focus_seconds: Count
    break_seconds: Count = 0
    focus_sessions: Count
    interruptions: Count


class SavedMeeting(Row):
    title: Line
    started_at: Moment
    seconds: Count
    status: str
    transcript: Long = ""
    minutes: Long = ""
    drafted: Long | None = None


class SavedPromise(Row):
    person: _text(100)
    what: _text(200)
    quote: Long = ""
    meeting: _text(200) = ""
    due_at: Moment | None = None
    done_at: Moment | None = None


class SavedMessage(Saved):
    created_at: Moment
    role: MessageRole
    content: Long
    engine: _text(40) | None = None


class SavedConversation(Row):
    updated_at: Moment
    title: _text(120)
    document_name: _text(200) | None = None
    document: Long | None = None
    messages: list[SavedMessage] = []


class Backup(Saved):
    doit_backup: int
    created_at: Moment
    projects: list[SavedProject] = []
    tasks: list[SavedTask] = []
    plans: list[SavedPlan] = []
    focus_sessions: list[SavedFocus] = []
    days: list[SavedDay] = []
    meetings: list[SavedMeeting] = []
    promises: list[SavedPromise] = []
    conversations: list[SavedConversation] = []


class RestoreOut(ApiModel):
    made_at: datetime
    adds: list[str]  # such as "12 tasks", ready to show
    kept: int  # things from the backup that are here already, and stay as they are
