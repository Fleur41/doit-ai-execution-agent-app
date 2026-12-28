import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BeforeValidator, Field

from app.models.enums import Priority, TaskStatus
from app.schemas.common import ApiModel, AwareDatetime, MaybeLink, StrictInput, Title
from app.services.tasks.repeat import clean

Minutes = Annotated[int, Field(ge=5, le=1440)]
Steps = Annotated[list[Title], Field(max_length=12)]


Repeat = Annotated[str | None, BeforeValidator(clean)]
REPEAT: Any = Field(None, description="""How often it comes back: "daily", "weekdays", "weekly", "weeks:2" (every \
two weeks), "monthly" or days such as "mon,thu". `deadline` is the first time, on the \
right day. null: once""")


REMIND: Any = Field(None, description="""The exact moment to remind them, only if they asked for a reminder: "remind \
me at 5" is today at 17:00. ISO 8601 with offset. It is not a deadline""")


class TaskCreate(StrictInput):
    title: Title
    description: str = Field("", max_length=4000)
    category: str = Field("General", min_length=1, max_length=40)
    priority: Priority = Priority.medium
    estimated_minutes: Minutes = 30
    deadline: AwareDatetime | None = None
    remind_at: AwareDatetime | None = REMIND
    steps: Steps = []
    depends_on: list[uuid.UUID] = Field([], max_length=20)
    project_id: uuid.UUID | None = Field(None, description="Only an id from `projects`")
    link: MaybeLink = Field(None, description="Only a web address that the user gave")
    repeat: Repeat = REPEAT
    starred: bool = Field(False, description="Only if they ask to star it or mark it as a favourite")


class TaskIn(TaskCreate):
    """From an app, which may choose the id: a task that was added offline can then be sent twice safely."""

    id: uuid.UUID | None = None


class TaskUpdate(StrictInput):
    """Only the fields that are sent change. `null` clears the deadline, reminder, project, link or repeating."""

    title: Title | None = None
    description: str | None = Field(None, max_length=4000)
    category: str | None = Field(None, min_length=1, max_length=40)
    priority: Priority | None = None
    status: TaskStatus | None = None
    estimated_minutes: Minutes | None = None
    deadline: AwareDatetime | None = None
    remind_at: AwareDatetime | None = REMIND
    steps: Steps | None = None
    depends_on: list[uuid.UUID] | None = Field(None, max_length=20)
    project_id: uuid.UUID | None = Field(None, description="Only an id from `projects`")
    link: MaybeLink = Field(None, description="Only a web address that the user gave")
    repeat: Repeat = REPEAT
    starred: bool | None = None


class StepUpdate(StrictInput):
    is_done: bool


class DoTask(StrictInput):
    instructions: str = Field("", max_length=4000)
    may_ask: bool = True  # false: write it with what is known


class StepOut(ApiModel):
    id: uuid.UUID
    title: str
    is_done: bool


class TaskOut(ApiModel):
    id: uuid.UUID
    title: str
    description: str
    category: str
    status: TaskStatus
    priority: Priority
    source: str
    estimated_minutes: int
    deadline: datetime | None
    remind_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    output: str
    steps: list[StepOut]
    depends_on_ids: list[uuid.UUID]
    project_id: uuid.UUID | None
    link: str | None
    repeat: str | None
    starred: bool
    done_days: list[date]  # when a repeating task was finished before, oldest first


class TaskCounts(ApiModel):
    open: int
    in_progress: int
    completed: int


class TaskWork(TaskOut):
    questions: list[str] = []  # DOIT needs these answered first, and wrote nothing
