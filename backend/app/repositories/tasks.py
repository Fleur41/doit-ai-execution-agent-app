import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import FocusSession, Task, task_dependencies
from app.models.enums import OPEN_STATUSES, Priority, TaskStatus

_PRIORITY_ORDER = case({"urgent": 0, "high": 1, "medium": 2, "low": 3}, value=Task.priority)


class TaskRepository:
    def __init__(self, db: Session, user_id: uuid.UUID):
        self.db, self.user_id = db, user_id

    def search(
        self,
        *,
        statuses: Sequence[TaskStatus] | None = None,
        query: str | None = None,
        priority: Priority | None = None,
        category: str | None = None,
        project_id: uuid.UUID | None = None,
        starred: bool = False,
        due_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[Sequence[Task], int]:
        stmt = select(Task).where(Task.user_id == self.user_id)
        if statuses:
            stmt = stmt.where(Task.status.in_(statuses))
        if query:
            stmt = stmt.where(Task.title.icontains(query, autoescape=True))
        if priority:
            stmt = stmt.where(Task.priority == priority)
        if category:
            stmt = stmt.where(func.lower(Task.category) == func.lower(category))
        if project_id:
            stmt = stmt.where(Task.project_id == project_id)
        if starred:
            stmt = stmt.where(Task.starred)
        if due_before:
            stmt = stmt.where(Task.deadline <= due_before)
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        is_open = case((Task.status.in_(OPEN_STATUSES), 0), else_=1)
        order = (is_open, Task.completed_at.desc(), Task.deadline.asc().nulls_last(), _PRIORITY_ORDER, Task.id)
        return self.db.scalars(stmt.order_by(*order).limit(limit).offset(offset)).all(), total

    def counts(self, project_id: uuid.UUID | None = None) -> dict[str, int]:
        """For the tabs. What is in progress is also open."""
        stmt = select(Task.status, func.count()).where(Task.user_id == self.user_id)
        if project_id:
            stmt = stmt.where(Task.project_id == project_id)
        found = dict(self.db.execute(stmt.group_by(Task.status)).tuples().all())
        return {
            "open": sum(found.get(s, 0) for s in OPEN_STATUSES),
            "in_progress": found.get(TaskStatus.in_progress, 0), "completed": found.get(TaskStatus.completed, 0),
        }

    def categories(self, statuses: Sequence[TaskStatus] | None = None) -> Sequence[str]:
        name = func.lower(Task.category)
        stmt = select(name).where(Task.user_id == self.user_id)
        if statuses:
            stmt = stmt.where(Task.status.in_(statuses))
        return self.db.scalars(stmt.group_by(name).order_by(func.count().desc(), name).limit(20)).all()

    def open(self, limit: int = 50) -> Sequence[Task]:
        return self.search(statuses=OPEN_STATUSES, limit=limit)[0]

    def many(self, ids: Sequence[uuid.UUID]) -> list[Task]:
        if not ids:
            return []
        rows = self.db.scalars(select(Task).where(Task.user_id == self.user_id, Task.id.in_(ids))).all()
        if len(rows) != len(set(ids)):
            raise NotFound("One or more tasks were not found.")
        return list(rows)

    def dependency_edges(self) -> dict[uuid.UUID, set[uuid.UUID]]:
        edges: dict[uuid.UUID, set[uuid.UUID]] = {}
        stmt = select(task_dependencies).join(Task, Task.id == task_dependencies.c.task_id)
        for task_id, dep_id in self.db.execute(stmt.where(Task.user_id == self.user_id)):
            edges.setdefault(task_id, set()).add(dep_id)
        return edges

    def focused_minutes(self, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
        stmt = (
            select(FocusSession.task_id, func.sum(FocusSession.focused_seconds))
            .where(FocusSession.user_id == self.user_id, FocusSession.task_id.in_(ids))
            .group_by(FocusSession.task_id)
        )
        return {task_id: int(seconds) // 60 for task_id, seconds in self.db.execute(stmt)}
