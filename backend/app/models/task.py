import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String, Table, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Entity
from app.models.enums import Priority, TaskSource, TaskStatus

task_dependencies = Table(
    "task_dependencies",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("depends_on_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True, index=True),
    CheckConstraint("task_id <> depends_on_id", name="no_self_dependency"),
)


class Task(Entity):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_status", "user_id", "status"),
        Index("ix_tasks_user_deadline", "user_id", "deadline"),
        Index("ix_tasks_project", "project_id"),
        Index("ix_tasks_remind_at", "remind_at", postgresql_where=text("remind_at IS NOT NULL")),
        Index("ix_tasks_user_completed", "user_id", "completed_at"),
        CheckConstraint("estimated_minutes BETWEEN 5 AND 1440", name="estimated_minutes"),
        CheckConstraint("status IN ('pending','in_progress','completed','cancelled')", name="status"),
        CheckConstraint("priority IN ('low','medium','high','urgent')", name="priority"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40), default="General")
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.pending)
    priority: Mapped[str] = mapped_column(String(8), default=Priority.medium)
    source: Mapped[str] = mapped_column(String(8), default=TaskSource.manual)
    estimated_minutes: Mapped[int] = mapped_column(default=30)
    deadline: Mapped[datetime | None]
    remind_at: Mapped[datetime | None]  # the moment the user asked to be reminded
    completed_at: Mapped[datetime | None]
    repeat: Mapped[str | None] = mapped_column(String(32))  # see services/tasks/repeat.py
    # The one before it, when it repeats. Unique: finishing a task twice at once still brings back only one.
    previous_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), unique=True)
    done_days: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")  # of the ones before it
    starred: Mapped[bool] = mapped_column(default=False, server_default="false")
    link: Mapped[str | None] = mapped_column(Text)  # the web page it is about
    output: Mapped[str] = mapped_column(Text, default="", server_default="")  # what DOIT wrote for this task

    steps: Mapped[list["TaskStep"]] = relationship(
        cascade="all, delete-orphan", order_by="TaskStep.position", lazy="selectin"
    )
    depends_on: Mapped[list["Task"]] = relationship(
        secondary=task_dependencies,
        primaryjoin="Task.id == task_dependencies.c.task_id",
        secondaryjoin="Task.id == task_dependencies.c.depends_on_id",
        lazy="selectin",
        join_depth=1,
    )

    @property
    def depends_on_ids(self) -> list[uuid.UUID]:
        return [t.id for t in self.depends_on]


class TaskStep(Entity):
    __tablename__ = "task_steps"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    is_done: Mapped[bool] = mapped_column(default=False)
