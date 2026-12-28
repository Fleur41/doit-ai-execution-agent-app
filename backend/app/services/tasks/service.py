import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, delete, select, update
from sqlalchemy.orm import Session

from app.core.clock import local_day, utcnow, zone
from app.core.errors import AppError, NotFound
from app.models import DailyPlan, Project, ScheduledTask, Task, TaskStep, User
from app.models.enums import OPEN_STATUSES, BlockStatus, PlanStatus, TaskSource, TaskStatus
from app.repositories.base import get_owned
from app.repositories.tasks import TaskRepository
from app.schemas.tasks import TaskCreate, TaskUpdate
from app.services.productivity.service import ProductivityService
from app.services.tasks.repeat import following, settle

KEEP_DAYS = 14  # how many earlier times a repeating task remembers


class TaskService:
    """Methods flush; callers that own the transaction pass commit=False."""

    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.repo = TaskRepository(db, user.id)

    def get(self, task_id: uuid.UUID) -> Task:
        return get_owned(self.db, Task, self.user.id, task_id)

    def create(
        self, data: TaskCreate, *, source: TaskSource = TaskSource.manual, commit: bool = True,
        task_id: uuid.UUID | None = None,
    ) -> Task:
        if task_id and (known := self.db.get(Task, task_id)):
            if known.user_id == self.user.id:
                return known  # sent again, because the first answer got lost
            raise AppError("Please add this task again.", code="id_taken")
        fields = data.model_dump(exclude={"id", "steps", "depends_on"}) | ({"id": task_id} if task_id else {})
        self._check_project(data.project_id)
        fields["repeat"], fields["deadline"] = self.settled(data.repeat, data.deadline or data.remind_at)
        if not data.repeat:
            fields["deadline"] = data.deadline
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
            if value is not None or key in ("deadline", "remind_at", "project_id", "link", "repeat"):
                setattr(task, key, value)
        if changes.keys() & {"repeat", "deadline"}:
            task.repeat, task.deadline = self.settled(task.repeat, task.deadline)
        if steps is not None:
            task.steps = self._steps(task, steps)
        if deps is not None:
            self._check_cycle(task.id, deps)
            task.depends_on = self.repo.many(deps)
        if status:
            self._set_status(task, status)
        self._finish(commit)
        return task

    @staticmethod
    def _steps(task: Task, titles: Sequence[str]) -> list[TaskStep]:
        """A step that is still there stays the same one, so a tick that arrives later still finds it."""
        known, kept = list(task.steps), []
        for i, title in enumerate(titles):
            step = next((s for s in known if s.title == title), None)
            if step:
                known.remove(step)
                step.position = i
            kept.append(step or TaskStep(position=i, title=title, is_done=False))
        return kept

    def complete(self, task_id: uuid.UUID, *, commit: bool = True) -> Task:
        task = self.get(task_id)
        self._set_status(task, TaskStatus.completed)
        self._finish(commit)
        return task

    def settled(self, repeat: str | None, deadline: datetime | None) -> tuple[str | None, datetime | None]:
        """A repeating task always has a deadline: without one it would not be clear when it comes back."""
        return settle(repeat, deadline, utcnow(), zone(self.user), self.user.preferences.work_end)

    def skip(self, task_id: uuid.UUID) -> Task:
        """Not this time: a repeating task moves on to its next day."""
        task = self.get(task_id)
        if not task.repeat or not task.deadline or task.status not in OPEN_STATUSES:
            raise AppError("Only an open task that repeats can be skipped.", code="not_repeating")
        due = following(task.repeat, task.deadline, utcnow(), zone(self.user))
        task.remind_at, task.deadline = self._remind_again(task, due), due
        task.status = TaskStatus.pending
        for step in task.steps:
            step.is_done = False
        self.db.execute(  # its time is free again, and it does not count as missed
            delete(ScheduledTask).where(
                ScheduledTask.task_id == task.id, ScheduledTask.plan_id.in_(self._active_plans()),
                ScheduledTask.status != BlockStatus.completed,
            )
        )
        self.db.flush()
        ProductivityService(self.db, self.user).refresh_day(local_day(self.user))
        self._finish(True)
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
        if task.repeat:
            self.db.flush()
            self.db.refresh(task, with_for_update=True)  # finished twice at once, it must come back only once
        if status == task.status:
            return
        previously = task.completed_at
        task.status = status
        task.completed_at = utcnow() if status == TaskStatus.completed else None
        self.db.flush()
        if status in (TaskStatus.completed, TaskStatus.cancelled):
            # Release the task's remaining time in every live plan.
            blocks = ScheduledTask.task_id == task.id, ScheduledTask.plan_id.in_(self._active_plans())
            self.db.execute(
                update(ScheduledTask)
                .where(*blocks, ScheduledTask.status == BlockStatus.scheduled)
                .values(status=BlockStatus.completed)
            )
        if status == TaskStatus.completed:
            self._come_back(task)
        elif previously:
            self._take_back(task)
        metrics = ProductivityService(self.db, self.user)
        metrics.refresh_day(local_day(self.user))
        if previously:
            metrics.refresh_day(local_day(self.user, previously))

    def _remind_again(self, task: Task, due: datetime) -> datetime | None:
        """As long before the next deadline as before this one, by the clock on the wall."""
        if not task.remind_at or not task.deadline:
            return None
        tz = zone(self.user)
        before = task.deadline.astimezone(tz).replace(tzinfo=None) - task.remind_at.astimezone(tz).replace(tzinfo=None)
        return (due.astimezone(tz).replace(tzinfo=None) - before).replace(tzinfo=tz).astimezone(UTC)

    def _active_plans(self) -> Select[tuple[uuid.UUID]]:
        return select(DailyPlan.id).where(DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active)

    def _next(self, task: Task) -> Task | None:
        return self.db.scalar(select(Task).where(Task.user_id == self.user.id, Task.previous_id == task.id))

    def _come_back(self, task: Task) -> None:
        """The finished one stays as it is, so that it counts for its day. A fresh copy takes its place."""
        if not task.repeat or not task.deadline or self._next(task):
            return
        same = (
            "title", "description", "category", "priority", "source", "estimated_minutes", "project_id", "link",
            "starred",
        )
        due = following(task.repeat, task.deadline, utcnow(), zone(self.user))
        copy = Task(
            user_id=self.user.id, previous_id=task.id, status=TaskStatus.pending, repeat=task.repeat,
            deadline=due, remind_at=self._remind_again(task, due),
            done_days=[*task.done_days, local_day(self.user).isoformat()][-KEEP_DAYS:],
            **{name: getattr(task, name) for name in same},
        )
        copy.steps = [TaskStep(position=s.position, title=s.title) for s in task.steps]
        self.db.add(copy)

    def _take_back(self, task: Task) -> None:
        """Finished by mistake: the copy goes again, unless somebody already worked on it or changed it."""
        copy = self._next(task) if task.repeat else None
        untouched = copy and copy.status == TaskStatus.pending and copy.updated_at == copy.created_at
        if copy and untouched and not copy.output and not any(s.is_done for s in copy.steps):
            self.db.delete(copy)
            self.db.flush()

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
