import uuid
from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from app.models.enums import Color
from app.schemas.common import ApiModel, AwareDatetime, StrictInput

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ProjectCreate(StrictInput):
    name: ProjectName
    color: Color | None = None  # None: the next one that is not in use
    deadline: AwareDatetime | None = None


class ProjectUpdate(StrictInput):
    """Only the fields that are sent change. `deadline: null` clears the deadline."""

    name: ProjectName | None = None
    color: Color | None = None
    deadline: AwareDatetime | None = None


class ProjectOut(ApiModel):
    id: uuid.UUID
    name: str
    color: Color
    deadline: datetime | None
    tasks_open: int
    tasks_done: int
    minutes_left: int  # the estimates of the open tasks
