import uuid
from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.clock import local_day, utcnow
from app.core.errors import AppError, NotFound
from app.models import DailyPlan, Project, ScheduledTask, Task, TaskStep, User
from app.models.enums import BlockStatus, PlanStatus, TaskSource, TaskStatus
from app.repositories.base import get_owned
from app.repositories.tasks import TaskRepository
from app.schemas.tasks import TaskCreate, TaskUpdate
from app.services.productivity.service import ProductivityService


class TaskService:
    """Methods flush; callers that own the transaction pass commit=False."""

    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.repo = TaskRepository(db, user.id)

    def get(self, task_id: uuid.UUID) -> Task:
        return get_owned(self.db, Task, self.user.id, task_id)

    def create(self, data: TaskCreate, *, source: TaskSource = TaskSource.manual, commit: bool = True) -> Task:
        fields = data.model_dump(exclude={"steps", "depends_on"})
        self._check_project(data.project_id)
        task = Task(user_id=self.user.id, source=source, status=TaskStatus.pending, **fields)
        task.steps = [TaskStep(position=i, title=t) for i, t in enumerate(data.steps)]
        task.depends_on = self.repo.many(data.depends_on)
        self.db.add(task)
        self._finish(commit)
        return task

    def update(self, task_id: uuid.UUID, data: TaskUpdate, *, commit: bool = True) -> Task:
        task = self.get(task_id)
        changes = data.model_dump(exclude_unset=True)
        steps, deps = changes.pop("steps", None), changes.pop("depends_on", None)
        status = changes.pop("status", None)
        self._check_project(changes.get("project_id"))
        for key, value in changes.items():
            if value is not None or key in ("deadline", "project_id", "link"):
                setattr(task, key, value)
        if steps is not None:
            done = {s.title for s in task.steps if s.is_done}
            task.steps = [TaskStep(position=i, title=t, is_done=t in done) for i, t in enumerate(steps)]
        if deps is not None:
            self._check_cycle(task.id, deps)
            task.depends_on = self.repo.many(deps)
        if status:
            self._set_status(task, status)
        self._finish(commit)
        return task

    def complete(self, task_id: uuid.UUID, *, commit: bool = True) -> Task:
        task = self.get(task_id)
        self._set_status(task, TaskStatus.completed)
        self._finish(commit)
        return task

    def set_step(self, task_id: uuid.UUID, step_id: uuid.UUID, is_done: bool) -> Task:
        task = self.get(task_id)
        step = next((s for s in task.steps if s.id == step_id), None)
        if step is None:
            raise NotFound("Step not found.")
        step.is_done = is_done
        self._finish(True)
        return task

    def delete(self, task_id: uuid.UUID, *, commit: bool = True) -> str:
        task = self.get(task_id)
        title, completed_at = task.title, task.completed_at
        self.db.delete(task)
        self.db.flush()
        if completed_at:
            ProductivityService(self.db, self.user).refresh_day(local_day(self.user, completed_at))
        self._finish(commit)
        return title

    def _set_status(self, task: Task, status: TaskStatus) -> None:
        if status == task.status:
            return
        previously = task.completed_at
        task.status = status
        task.completed_at = utcnow() if status == TaskStatus.completed else None
        self.db.flush()
        if status in (TaskStatus.completed, TaskStatus.cancelled):
            # Release the task's remaining time in every live plan.
            plans = select(DailyPlan.id).where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active
            )
            blocks = ScheduledTask.task_id == task.id, ScheduledTask.plan_id.in_(plans)
            self.db.execute(
                update(ScheduledTask)
                .where(*blocks, ScheduledTask.status == BlockStatus.scheduled)
                .values(status=BlockStatus.completed)
            )
        metrics = ProductivityService(self.db, self.user)
        metrics.refresh_day(local_day(self.user))
        if previously:
            metrics.refresh_day(local_day(self.user, previously))

    def _check_project(self, project_id: uuid.UUID | None) -> None:
        if project_id:
            get_owned(self.db, Project, self.user.id, project_id)

    def _check_cycle(self, task_id: uuid.UUID, deps: Sequence[uuid.UUID]) -> None:
        edges = self.repo.dependency_edges()
        stack, seen = list(deps), set()
        while stack:
            node = stack.pop()
            if node == task_id:
                raise AppError("These tasks would depend on each other in a loop.", code="dependency_cycle")
            if node not in seen:
                seen.add(node)
                stack.extend(edges.get(node, ()))

    def _finish(self, commit: bool) -> None:
        self.db.flush()
        if commit:
            self.db.commit()
