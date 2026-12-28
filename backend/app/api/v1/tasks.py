import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, Db, Limit, Offset
from app.core.rate_limit import hit
from app.models.enums import OPEN_STATUSES, Priority, TaskStatus
from app.schemas.common import Page
from app.schemas.tasks import DoTask, StepUpdate, TaskCounts, TaskIn, TaskOut, TaskUpdate, TaskWork
from app.services.ai.doer import TaskDoer
from app.services.planner.service import PlannerService
from app.services.sarvam.client import SarvamService, get_sarvam
from app.services.tasks.service import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])
StatusFilter = Literal["open", "in_progress", "completed", "all"]
FILTERS = {
    "open": OPEN_STATUSES, "in_progress": (TaskStatus.in_progress,), "completed": (TaskStatus.completed,), "all": None,
}


@router.get("", response_model=Page[TaskOut])
def list_tasks(
    db: Db, user: CurrentUser, status: StatusFilter = "all",
    q: str | None = Query(None, max_length=100), priority: Priority | None = None,
    category: str | None = Query(None, max_length=40), project_id: uuid.UUID | None = None, starred: bool = False,
    limit: Limit = 50, offset: Offset = 0,
):
    items, total = TaskService(db, user).repo.search(
        statuses=FILTERS[status], query=q, priority=priority, category=category, project_id=project_id, starred=starred,
        limit=limit, offset=offset,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/categories", response_model=list[str])
def categories(db: Db, user: CurrentUser, status: StatusFilter = "all"):
    """The categories in use, most used first. "work" and "Work" are the same one."""
    return TaskService(db, user).repo.categories(FILTERS[status])


@router.get("/counts", response_model=TaskCounts)
def counts(db: Db, user: CurrentUser, project_id: uuid.UUID | None = None):
    return TaskService(db, user).repo.counts(project_id)


@router.get("/prioritized", response_model=list[TaskOut])
def prioritized(db: Db, user: CurrentUser):
    return PlannerService(db, user).prioritized()


@router.post("", response_model=TaskOut, status_code=201)
def create_task(data: TaskIn, db: Db, user: CurrentUser):
    return TaskService(db, user).create(data, task_id=data.id)


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: uuid.UUID, db: Db, user: CurrentUser):
    return TaskService(db, user).get(task_id)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: uuid.UUID, data: TaskUpdate, db: Db, user: CurrentUser):
    return TaskService(db, user).update(task_id, data)


@router.post("/{task_id}/skip", response_model=TaskOut)
def skip_task(task_id: uuid.UUID, db: Db, user: CurrentUser):
    """Moves a repeating task on to its next day."""
    return TaskService(db, user).skip(task_id)


@router.patch("/{task_id}/steps/{step_id}", response_model=TaskOut)
def update_step(task_id: uuid.UUID, step_id: uuid.UUID, data: StepUpdate, db: Db, user: CurrentUser):
    return TaskService(db, user).set_step(task_id, step_id, data.is_done)


@router.post("/{task_id}/do", response_model=TaskWork)
def do_task(
    task_id: uuid.UUID, data: DoTask, db: Db, user: CurrentUser, sarvam: Annotated[SarvamService, Depends(get_sarvam)]
):
    """Writes what the task needs (an email, notes, questions, a checklist) and saves it on the task."""
    hit("agent", str(user.id), 15)
    request = data.instructions or "Do this task for me."
    work = TaskDoer(db, user, sarvam).run(request, task_id, may_ask=data.may_ask)
    task = TaskOut.model_validate(TaskService(db, user).get(task_id))
    return TaskWork(**task.model_dump(), questions=work.questions)


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: uuid.UUID, db: Db, user: CurrentUser):
    TaskService(db, user).delete(task_id)
