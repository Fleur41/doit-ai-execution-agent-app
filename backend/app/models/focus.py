import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity
from app.models.enums import FocusStatus
from app.models.task import Task


class FocusSession(Entity):
    __tablename__ = "focus_sessions"
    __table_args__ = (
        Index("ix_focus_sessions_user_started", "user_id", "started_at"),
        Index("uq_focus_sessions_active", "user_id", unique=True, postgresql_where=text("status = 'active'")),
        CheckConstraint("planned_minutes BETWEEN 1 AND 180", name="planned_minutes"),
        CheckConstraint("status IN ('active','completed','abandoned')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(12), default=FocusStatus.active)
    planned_minutes: Mapped[int]
    break_minutes: Mapped[int]
    started_at: Mapped[datetime]
    paused_at: Mapped[datetime | None]
    paused_seconds: Mapped[int] = mapped_column(default=0)
    ended_at: Mapped[datetime | None]
    break_seconds: Mapped[int] = mapped_column(default=0, server_default="0")  # the break that was really taken after it
    focused_seconds: Mapped[int] = mapped_column(default=0)  # final value, written when the session ends

    task: Mapped[Task | None] = relationship(lazy="selectin")
    interruptions: Mapped[list["FocusInterruption"]] = relationship(
        cascade="all, delete-orphan", order_by="FocusInterruption.created_at", lazy="selectin"
    )

    @property
    def task_title(self) -> str | None:
        return self.task.title if self.task else None


class FocusInterruption(Entity):
    __tablename__ = "focus_interruptions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("focus_sessions.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(120))
