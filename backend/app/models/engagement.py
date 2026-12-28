import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Entity


class Reminder(Entity):
    __tablename__ = "reminders"
    __table_args__ = (
        # Makes every scheduled job safe to re-run: the same reminder can only exist once.
        UniqueConstraint("user_id", "dedupe_key", name="uq_reminders_dedupe"),
        Index("ix_reminders_user_created", "user_id", "created_at"),
        Index("ix_reminders_snoozed_until", "snoozed_until", postgresql_where=text("snoozed_until IS NOT NULL")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None]
    snoozed_until: Mapped[datetime | None]  # hidden until then, when it arrives again
    dismissed_at: Mapped[datetime | None]  # removed by the user. The row stays, or a job would write it again.


class ProductivityMetric(Entity):
    """Daily roll-up, rebuilt from tasks/plans/sessions whenever one of them changes."""

    __tablename__ = "productivity_metrics"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_productivity_metrics_day"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date]
    tasks_completed: Mapped[int] = mapped_column(default=0)
    tasks_planned: Mapped[int] = mapped_column(default=0)
    focus_seconds: Mapped[int] = mapped_column(default=0)
    break_seconds: Mapped[int] = mapped_column(default=0, server_default="0")
    focus_sessions: Mapped[int] = mapped_column(default=0)
    interruptions: Mapped[int] = mapped_column(default=0)
