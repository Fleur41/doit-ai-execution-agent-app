import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity
from app.models.enums import BlockStatus, PlanStatus
from app.models.task import Task


class DailyPlan(Entity):
    __tablename__ = "daily_plans"
    __table_args__ = (
        Index("ix_daily_plans_user_date", "user_id", "plan_date"),
        # The database itself guarantees a single active plan per user per day.
        Index(
            "uq_daily_plans_active", "user_id", "plan_date", unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        CheckConstraint("status IN ('proposed','active','superseded','rejected')", name="status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    plan_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(12), default=PlanStatus.proposed)
    available_minutes: Mapped[int]
    reason: Mapped[str] = mapped_column(Text, default="")
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("daily_plans.id", ondelete="SET NULL"))

    blocks: Mapped[list["ScheduledTask"]] = relationship(
        cascade="all, delete-orphan", order_by="ScheduledTask.starts_at", lazy="selectin"
    )


class ScheduledTask(Entity):
    __tablename__ = "scheduled_tasks"
    __table_args__ = (
        Index("ix_scheduled_tasks_status_ends", "status", "ends_at"),
        CheckConstraint("ends_at > starts_at", name="time_order"),
        CheckConstraint("kind IN ('task','break')", name="kind"),
        CheckConstraint("status IN ('scheduled','completed','missed')", name="status"),
        CheckConstraint("(kind = 'task') = (task_id IS NOT NULL)", name="task_has_id"),
    )

    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("daily_plans.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(12), default=BlockStatus.scheduled)
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]

    task: Mapped[Task | None] = relationship(lazy="selectin")

    @property
    def title(self) -> str:
        return self.task.title if self.task else "Break"
