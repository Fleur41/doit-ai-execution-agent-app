"""The weekly review: what got done, what slipped, and when the open tasks could be done. Only arithmetic, no AI."""

from collections.abc import Sequence
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import day_bounds, local_day, utcnow
from app.core.errors import AppError
from app.models import DailyPlan, ScheduledTask, Task, User
from app.models.enums import OPEN_STATUSES, BlockStatus, PlanStatus, TaskStatus
from app.repositories.tasks import TaskRepository
from app.schemas.planner import BlockOut, BusyTime, Review, Slipped
from app.services.planner.service import PlannerService, Window
from app.services.productivity.service import ProductivityService

DAYS = 7
MOST = 50  # tasks in one plan
LATE = " finishes after its deadline."


class ReviewService:
    def __init__(self, db: Session, user: User, busy: Sequence[BusyTime] = ()):
        self.db, self.user = db, user
        self.planner = PlannerService(db, user, busy)

    def week(self, weekend: bool = False, leave_out: Sequence[UUID] = ()) -> Review:
        self.planner.detect_missed()
        today, now = local_day(self.user), utcnow()
        since = today - timedelta(days=DAYS - 1)
        numbers = ProductivityService(self.db, self.user).summary(DAYS)
        best = max(numbers["trend"], key=lambda p: p["tasks_completed"])
        finished = self.db.scalars(
            select(Task.title).where(
                Task.user_id == self.user.id, Task.status == TaskStatus.completed,
                Task.completed_at >= day_bounds(self.user, since)[0],
            ).order_by(Task.completed_at.desc())
        ).all()

        tasks = TaskRepository(self.db, self.user.id).open()
        planned = self._planned()
        missed = {b.task_id: b.starts_at for b in self.planner.unrecovered()}
        slipped = []
        for task in tasks:
            if task.id in planned:
                continue  # it has a new time already
            if task.deadline and task.deadline < now:
                slipped.append(Slipped(id=task.id, title=task.title, why="due", at=task.deadline))
            elif task.id in missed:
                slipped.append(Slipped(id=task.id, title=task.title, why="planned", at=missed[task.id]))

        windows = self._ahead(weekend)
        days = [local_day(self.user, start) for start, _ in windows]
        # What has a time already keeps it, and a repeating task belongs to its own day.
        free = [t.id for t in tasks if t.id not in planned and t.id not in leave_out and self._fits(t, days)][:MOST]
        schedules = self.planner.preview_days(self.planner.open_items(free, days[-1]), windows)
        late = {f"“{t.title}”{LATE}" for t in tasks if t.deadline and t.deadline < now}  # the user knows
        return Review(
            start=since, end=today,
            finished=list(finished), completion_rate=numbers["completion_rate"],
            previous_completion_rate=numbers["previous_completion_rate"], focus_minutes=numbers["focus_minutes"],
            best_day=best["day"] if best["tasks_completed"] else None,
            slipped=slipped, open=len(tasks), already_planned=len(planned),
            days=days, task_ids=free,
            blocks=[
                BlockOut(
                    kind=b.kind, title=b.title, starts_at=b.starts_at, ends_at=b.ends_at,
                    task_id=UUID(b.key) if b.key else None,
                )
                for s in schedules for b in s.blocks
            ],
            warnings=[w for s in schedules for w in s.warnings if w not in late],
        )

    def plan(self, days: Sequence[date], task_ids: Sequence[UUID]) -> list[DailyPlan]:
        """After the user's yes."""
        today = local_day(self.user)
        if any(not today <= day <= today + timedelta(days=DAYS) for day in days):
            raise AppError("These days have changed. Open the review again.", code="nothing_to_plan")
        windows = [w for day in sorted(set(days)) for w in self.planner.windows(1, first=day)]
        windows = list(dict.fromkeys(windows))  # today becomes tomorrow once it is nearly over
        plans = self.planner.use_days(task_ids, windows, "From your weekly review.")
        self.db.commit()
        return plans

    def _ahead(self, weekend: bool) -> list[Window]:
        windows = self.planner.windows(DAYS)
        return [w for w in windows if weekend or local_day(self.user, w[0]).weekday() < 5]

    def _fits(self, task: Task, days: Sequence[date]) -> bool:
        if not task.repeat or not task.deadline:
            return True
        day = local_day(self.user, task.deadline)
        return day in days or day < days[0]

    def _planned(self) -> set[UUID]:
        """Open tasks that still have a time ahead of them."""
        return set(self.db.scalars(
            select(ScheduledTask.task_id).join(DailyPlan).join(Task, Task.id == ScheduledTask.task_id).where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                ScheduledTask.status == BlockStatus.scheduled, Task.status.in_(OPEN_STATUSES),
            )
        ))
