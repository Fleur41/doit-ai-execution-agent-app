import uuid
from datetime import datetime
from typing import Annotated

from pydantic import Field

from app.models.enums import Priority, TaskStatus
from app.schemas.common import ApiModel, AwareDatetime, MaybeLink, StrictInput, Title

Minutes = Annotated[int, Field(ge=5, le=1440)]
Steps = Annotated[list[Title], Field(max_length=12)]


class TaskCreate(StrictInput):
    title: Title
    description: str = Field("", max_length=4000)
    category: str = Field("General", min_length=1, max_length=40)
    priority: Priority = Priority.medium
    estimated_minutes: Minutes = 30
    deadline: AwareDatetime | None = None
    steps: Steps = []
    depends_on: list[uuid.UUID] = Field([], max_length=20)
    project_id: uuid.UUID | None = Field(None, description="Only an id from `projects`")
    link: MaybeLink = Field(None, description="Only a web address that the user gave")


class TaskUpdate(StrictInput):
    """Only the fields that are sent change. `null` clears the deadline, the project or the link."""

    title: Title | None = None
    description: str | None = Field(None, max_length=4000)
    category: str | None = Field(None, min_length=1, max_length=40)
    priority: Priority | None = None
    status: TaskStatus | None = None
    estimated_minutes: Minutes | None = None
    deadline: AwareDatetime | None = None
    steps: Steps | None = None
    depends_on: list[uuid.UUID] | None = Field(None, max_length=20)
    project_id: uuid.UUID | None = Field(None, description="Only an id from `projects`")
    link: MaybeLink = Field(None, description="Only a web address that the user gave")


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
    completed_at: datetime | None
    created_at: datetime
    output: str
    steps: list[StepOut]
    depends_on_ids: list[uuid.UUID]
    project_id: uuid.UUID | None
    link: str | None


class TaskWork(TaskOut):
    questions: list[str] = []  # DOIT needs these answered first, and wrote nothing
