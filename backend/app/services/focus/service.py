import uuid
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import day_bounds, local_day, utcnow
from app.core.errors import AppError, Conflict
from app.models import DailyPlan, FocusInterruption, FocusSession, ScheduledTask, Task, User
from app.models.enums import OPEN_STATUSES, BlockStatus, FocusStatus, PlanStatus, TaskStatus
from app.repositories.base import get_owned
from app.schemas.focus import FocusFinish, FocusStart
from app.services.productivity.service import ProductivityService
from app.services.tasks.service import TaskService

ROUND = 4  # sessions until the long break


class FocusService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def active(self) -> FocusSession | None:
        return self.db.scalar(
            select(FocusSession).where(
                FocusSession.user_id == self.user.id, FocusSession.status == FocusStatus.active
            )
        )

    def history(self, limit: int, offset: int) -> tuple[Sequence[FocusSession], int]:
        stmt = select(FocusSession).where(
            FocusSession.user_id == self.user.id, FocusSession.status != FocusStatus.active
        )
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        page = stmt.order_by(FocusSession.started_at.desc()).limit(limit).offset(offset)
        return self.db.scalars(page).all(), total

    def start(self, data: FocusStart) -> FocusSession:
        prefs = self.user.preferences
        task = get_owned(self.db, Task, self.user.id, data.task_id) if data.task_id else None
        if task and task.status not in OPEN_STATUSES:
            raise AppError("That task is already finished.", code="task_closed")
        session = FocusSession(
            user_id=self.user.id,
            task_id=task.id if task else None,
            status=FocusStatus.active,
            planned_minutes=data.minutes or prefs.focus_minutes,
            break_minutes=self._break() if data.break_minutes is None else data.break_minutes,
            started_at=utcnow(),
        )
        self.db.add(session)
        if task:
            task.status = TaskStatus.in_progress
        try:
            self.db.commit()
        except IntegrityError as exc:  # the partial unique index decides, so a double click is safe
            self.db.rollback()
            raise Conflict("You already have a focus session running.", code="focus_active") from exc
        return session

    def _break(self) -> int:
        """Short, and long when this session completes a round of four."""
        start, end = day_bounds(self.user, local_day(self.user))
        done = self.db.scalar(
            select(func.count()).select_from(FocusSession).where(
                FocusSession.user_id == self.user.id, FocusSession.status == FocusStatus.completed,
                FocusSession.started_at >= start, FocusSession.started_at < end,
            )
        ) or 0
        prefs = self.user.preferences
        return prefs.long_break_minutes if done % ROUND == ROUND - 1 else prefs.break_minutes

    def restart(self, session_id: uuid.UUID) -> FocusSession:
        """The same session from its beginning. What was focused so far does not count."""
        session = self._running(session_id)
        session.started_at, session.paused_at, session.paused_seconds = utcnow(), None, 0
        self.db.commit()
        return session

    def rested(self, session_id: uuid.UUID, seconds: int) -> FocusSession:
        """The break after a session is over. It cannot have been longer than the time since then."""
        session = get_owned(self.db, FocusSession, self.user.id, session_id, lock=True)
        if session.ended_at is None:
            raise Conflict("This focus session is still running.", code="focus_active")
        since = int((utcnow() - session.ended_at).total_seconds())
        session.break_seconds = min(seconds, max(0, since), session.break_minutes * 60)
        self.db.flush()
        ProductivityService(self.db, self.user).refresh_day(local_day(self.user, session.started_at))
        self.db.commit()
        return session

    def pause(self, session_id: uuid.UUID) -> FocusSession:
        session = self._running(session_id)
        session.paused_at = session.paused_at or utcnow()
        self.db.commit()
        return session

    def resume(self, session_id: uuid.UUID) -> FocusSession:
        session = self._running(session_id)
        if session.paused_at:
            session.paused_seconds += int((utcnow() - session.paused_at).total_seconds())
            session.paused_at = None
        self.db.commit()
        return session

    def interrupt(self, session_id: uuid.UUID, reason: str) -> FocusSession:
        session = self._running(session_id)
        session.interruptions.append(FocusInterruption(reason=reason))
        self.db.commit()
        return session

    def finish(self, session_id: uuid.UUID, data: FocusFinish) -> FocusSession:
        session = get_owned(self.db, FocusSession, self.user.id, session_id, lock=True)
        if session.status != FocusStatus.active:
            return session  # a repeated finish is harmless
        now = utcnow()
        elapsed = ((session.paused_at or now) - session.started_at).total_seconds() - session.paused_seconds
        # Capped at the planned length: a forgotten timer must not inflate the statistics.
        session.focused_seconds = int(min(max(elapsed, 0), session.planned_minutes * 60))
        session.ended_at = now
        session.status = FocusStatus.abandoned if data.abandon else FocusStatus.completed
        self.db.flush()
        if session.task_id:
            if data.complete_task:
                TaskService(self.db, self.user).complete(session.task_id, commit=False)
            else:
                self._credit_blocks(session)
        ProductivityService(self.db, self.user).refresh_day(local_day(self.user, session.started_at))
        self.db.commit()
        return session

    def close_forgotten(self) -> bool:
        """End a session left running an hour past its planned end."""
        session = self.active()
        if not session or session.paused_at:
            return False
        planned_end = session.started_at + timedelta(
            minutes=session.planned_minutes, seconds=session.paused_seconds
        )
        if utcnow() < planned_end + timedelta(hours=1):
            return False
        self.finish(session.id, FocusFinish())
        return True

    def _credit_blocks(self, session: FocusSession) -> None:
        """Focused time ticks off the task's scheduled blocks, earliest first."""
        blocks = self.db.scalars(
            select(ScheduledTask)
            .join(DailyPlan)
            .where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                DailyPlan.plan_date == local_day(self.user), ScheduledTask.task_id == session.task_id,
                ScheduledTask.status == BlockStatus.scheduled,
            )
            .order_by(ScheduledTask.starts_at)
        )
        left = float(session.focused_seconds)
        for block in blocks:
            needed = (block.ends_at - block.starts_at).total_seconds() * 0.8
            if left < needed:
                break
            block.status = BlockStatus.completed
            left -= needed

    def _running(self, session_id: uuid.UUID) -> FocusSession:
        session = get_owned(self.db, FocusSession, self.user.id, session_id, lock=True)
        if session.status != FocusStatus.active:
            raise Conflict("This focus session has already ended.", code="focus_ended")
        return session
