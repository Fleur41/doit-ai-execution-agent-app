"""Everything shown on the analytics page, computed from the user's own rows."""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import extract, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.clock import day_bounds, local_day
from app.models import (
    DailyPlan,
    FocusInterruption,
    FocusSession,
    ProductivityMetric,
    ScheduledTask,
    Task,
    User,
)
from app.models.enums import OPEN_STATUSES, FocusStatus, PlanStatus, TaskStatus


class ProductivityService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def refresh_day(self, day: date) -> None:
        """Recompute one day from source rows. Safe to call any number of times."""
        start, end = day_bounds(self.user, day)
        completed = set(self._ids_completed(start, end))
        planned = set(
            self.db.scalars(
                select(ScheduledTask.task_id)
                .join(DailyPlan)
                .where(
                    DailyPlan.user_id == self.user.id, DailyPlan.plan_date == day,
                    DailyPlan.status == PlanStatus.active, ScheduledTask.task_id.is_not(None),
                )
            )
        )
        in_day = (
            FocusSession.user_id == self.user.id, FocusSession.status != FocusStatus.active,
            FocusSession.started_at >= start, FocusSession.started_at < end,
        )
        seconds, rested, sessions = self.db.execute(
            select(
                func.coalesce(func.sum(FocusSession.focused_seconds), 0),
                func.coalesce(func.sum(FocusSession.break_seconds), 0),
                func.count().filter(FocusSession.status == FocusStatus.completed),
            ).where(*in_day)
        ).one()
        interruptions = self.db.scalar(
            select(func.count()).select_from(FocusInterruption).join(FocusSession).where(*in_day)
        )
        values = {
            "tasks_completed": len(completed),
            "tasks_planned": len(planned | completed),
            "focus_seconds": int(seconds),
            "break_seconds": int(rested),
            "focus_sessions": sessions,
            "interruptions": interruptions,
        }
        stmt = insert(ProductivityMetric).values(id=uuid.uuid4(), user_id=self.user.id, day=day, **values)
        self.db.execute(stmt.on_conflict_do_update(constraint="uq_productivity_metrics_day", set_=values))

    def summary(self, days: int = 7) -> dict:
        today = local_day(self.user)
        rows = {
            m.day: m
            for m in self.db.scalars(
                select(ProductivityMetric).where(
                    ProductivityMetric.user_id == self.user.id,
                    ProductivityMetric.day > today - timedelta(days=366),
                )
            )
        }
        window = [today - timedelta(days=i) for i in reversed(range(days))]
        trend = [self._point(day, rows.get(day)) for day in window]
        before = [self._point(day, rows.get(day)) for day in (d - timedelta(days=days) for d in window)]
        completed = sum(p["tasks_completed"] for p in trend)
        pending = self.db.scalar(
            select(func.count()).select_from(Task).where(
                Task.user_id == self.user.id, Task.status.in_(OPEN_STATUSES)
            )
        )
        return {
            "days": days,
            "today": trend[-1],
            "tasks_completed": completed,
            "tasks_pending": pending,
            "completion_rate": self._rate(trend),
            "previous_completion_rate": self._rate(before),
            "focus_minutes": sum(p["focus_minutes"] for p in trend),
            "break_minutes": sum(p["break_minutes"] for p in trend),
            "focus_sessions": sum(p["focus_sessions"] for p in trend),
            "interruptions": sum(p["interruptions"] for p in trend),
            "streak_days": self._streak(rows, today),
            "trend": trend,
            "hours": self._hours(day_bounds(self.user, window[0])[0]),
        }

    @staticmethod
    def _rate(points: list[dict]) -> float | None:
        planned = sum(p["tasks_planned"] for p in points)
        return round(sum(p["tasks_completed"] for p in points) / planned, 3) if planned else None

    @staticmethod
    def _point(day: date, m: ProductivityMetric | None) -> dict:
        planned, completed = (m.tasks_planned, m.tasks_completed) if m else (0, 0)
        return {
            "day": day.isoformat(),
            "tasks_completed": completed,
            "tasks_planned": planned,
            "completion_rate": round(completed / planned, 3) if planned else None,
            "focus_minutes": round(m.focus_seconds / 60) if m else 0,
            "break_minutes": round(m.break_seconds / 60) if m else 0,
            "focus_sessions": m.focus_sessions if m else 0,
            "interruptions": m.interruptions if m else 0,
        }

    @staticmethod
    def _streak(rows: dict[date, ProductivityMetric], today: date) -> int:
        def counts(day: date) -> bool:
            m = rows.get(day)
            return bool(m and (m.tasks_completed or m.focus_sessions))

        # Today only extends a streak; an unfinished day does not break it.
        day = today if counts(today) else today - timedelta(days=1)
        streak = 0
        while counts(day):
            streak, day = streak + 1, day - timedelta(days=1)
        return streak

    def _hours(self, since: datetime) -> list[dict]:
        """Focus minutes by local hour of day, attributed to the hour a session started."""
        hour = extract("hour", func.timezone(self.user.preferences.timezone, FocusSession.started_at))
        rows = self.db.execute(
            select(hour, func.sum(FocusSession.focused_seconds))
            .where(FocusSession.user_id == self.user.id, FocusSession.started_at >= since)
            .group_by(hour)
        )
        found = {int(h): round(int(s) / 60) for h, s in rows}
        return [{"hour": h, "focus_minutes": found.get(h, 0)} for h in range(24)]

    def _ids_completed(self, start: datetime, end: datetime):
        return self.db.scalars(
            select(Task.id).where(
                Task.user_id == self.user.id, Task.status == TaskStatus.completed,
                Task.completed_at >= start, Task.completed_at < end,
            )
        )
