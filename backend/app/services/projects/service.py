"""Projects group the tasks that lead to one goal, and show how far along it is."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, Conflict
from app.models import Project, Task, User
from app.models.enums import OPEN_STATUSES, Color, TaskStatus
from app.repositories.base import get_owned
from app.schemas.projects import ProjectCreate, ProjectUpdate

MAX_PROJECTS = 100


class ProjectService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def list(self) -> list[dict[str, Any]]:
        """Projects with work left come first, the most urgent at the top."""
        is_open = Task.status.in_(OPEN_STATUSES)
        left = func.count(Task.id).filter(is_open)
        done = func.count(Task.id).filter(Task.status == TaskStatus.completed)
        minutes = func.coalesce(func.sum(Task.estimated_minutes).filter(is_open), 0)
        rows = self.db.execute(
            select(Project, left, done, minutes)
            .outerjoin(Task, Task.project_id == Project.id)
            .where(Project.user_id == self.user.id)
            .group_by(Project.id)
            .order_by((left == 0) & (done > 0), Project.deadline.asc().nulls_last(), Project.created_at.desc())
        )
        return [self._out(p, *counts) for p, *counts in rows]

    def get(self, project_id: uuid.UUID) -> Project:
        return get_owned(self.db, Project, self.user.id, project_id)

    def create(self, data: ProjectCreate) -> dict[str, Any]:
        project = self._add(data.name, data.color, data.deadline)
        self._commit()
        return self._shown(project)

    def named(self, name: str) -> Project:
        """The project with this name, which is created if there is none. The caller commits."""
        mine = select(Project).where(Project.user_id == self.user.id, func.lower(Project.name) == func.lower(name))
        return self.db.scalar(mine) or self._add(name)

    def update(self, project_id: uuid.UUID, data: ProjectUpdate) -> dict[str, Any]:
        project = self.get(project_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            if value is not None or key == "deadline":
                setattr(project, key, value)
        self._commit()
        return self._shown(project)

    def delete(self, project_id: uuid.UUID) -> None:
        """Its tasks stay, without a project."""
        self.db.delete(self.get(project_id))
        self.db.commit()

    def _add(self, name: str, color: Color | None = None, deadline: Any = None) -> Project:
        used = self.db.scalars(select(Project.color).where(Project.user_id == self.user.id)).all()
        if len(used) >= MAX_PROJECTS:
            raise AppError(f"You can have up to {MAX_PROJECTS} projects.", code="too_many_projects")
        project = Project(
            user_id=self.user.id, name=name, color=color or min(Color, key=used.count), deadline=deadline
        )
        self.db.add(project)
        self._flush()
        return project

    def _flush(self) -> None:
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise Conflict("You already have a project with that name.", code="project_exists") from exc

    def _commit(self) -> None:
        self._flush()
        self.db.commit()

    def _shown(self, project: Project) -> dict[str, Any]:
        return next(p for p in self.list() if p["id"] == project.id)

    @staticmethod
    def _out(project: Project, left: int, done: int, minutes: int) -> dict[str, Any]:
        return {
            "id": project.id, "name": project.name, "color": project.color, "deadline": project.deadline,
            "tasks_open": left, "tasks_done": done, "minutes_left": minutes,
        }
