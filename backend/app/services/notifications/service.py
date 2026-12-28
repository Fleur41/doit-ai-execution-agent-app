"""Accountability reminders. Every reminder has a dedupe key, so jobs can run as often as they like."""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import BigInteger, cast, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.clock import day_bounds, local_day, utcnow, zone
from app.core.errors import NotFound
from app.models import DailyPlan, Reminder, ScheduledTask, Task, User
from app.models.enums import OPEN_STATUSES, BlockKind, BlockStatus, PlanStatus, ReminderKind
from app.repositories.base import get_owned
from app.services.commitments.service import CommitmentService
from app.services.planner.service import PlannerService
from app.services.productivity.service import ProductivityService

# These are about something the user is about to lose, or is waiting for, so they ignore the daily cap.
UNCAPPED = {
    ReminderKind.deadline, ReminderKind.focus, ReminderKind.minutes, ReminderKind.promise, ReminderKind.asked,
}
LATE = timedelta(days=1)  # how long after its moment a reminder is still worth sending, if the server was off


class NotificationService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def list(self, limit: int, offset: int) -> tuple[Sequence[Reminder], int, int]:
        mine = (
            (Reminder.user_id == self.user.id) & Reminder.dismissed_at.is_(None) & Reminder.snoozed_until.is_(None)
        )
        total, unread = self.db.execute(
            select(func.count(), func.count().filter(Reminder.read_at.is_(None))).where(mine)
        ).one()
        page = select(Reminder).where(mine).order_by(Reminder.created_at.desc()).limit(limit).offset(offset)
        return self.db.scalars(page).all(), total, unread

    def mark_all_read(self) -> None:
        self.db.execute(
            update(Reminder)
            .where(Reminder.user_id == self.user.id, Reminder.read_at.is_(None))
            .values(read_at=utcnow())
        )
        self.db.commit()

    def snooze(self, reminder_id: uuid.UUID, until: datetime) -> Reminder:
        """Hides it until then. The worker brings it back."""
        reminder = self._get(reminder_id)
        reminder.snoozed_until, reminder.read_at = until, utcnow()
        self.db.commit()
        return reminder

    def dismiss(self, reminder_id: uuid.UUID) -> None:
        reminder = self._get(reminder_id)
        reminder.dismissed_at, reminder.snoozed_until = utcnow(), None
        self.db.commit()

    def _get(self, reminder_id: uuid.UUID) -> Reminder:
        reminder = get_owned(self.db, Reminder, self.user.id, reminder_id)
        if reminder.dismissed_at:
            raise NotFound("Reminder not found.")
        return reminder

    def send(
        self, kind: ReminderKind, key: str, title: str, body: str = "", task_id: uuid.UUID | None = None
    ) -> bool:
        prefs = self.user.preferences
        # A moment that the user chose is kept, also when they switched off what DOIT thinks of by itself.
        if not prefs.reminders_enabled and kind != ReminderKind.asked:
            return False
        if kind not in UNCAPPED:
            start, end = day_bounds(self.user, local_day(self.user))
            sent = self.db.scalar(
                select(func.count()).select_from(Reminder).where(
                    Reminder.user_id == self.user.id, Reminder.created_at >= start, Reminder.created_at < end
                )
            )
            if (sent or 0) >= prefs.max_daily_reminders:
                return False
        stmt = insert(Reminder).values(
            id=uuid.uuid4(), user_id=self.user.id, task_id=task_id, kind=kind, title=title[:200], body=body,
            dedupe_key=key,
        )
        stmt = stmt.on_conflict_do_nothing(constraint="uq_reminders_dedupe").returning(Reminder.id)
        created = self.db.scalar(stmt) is not None
        self.db.commit()
        return created

    # --- checks run by the worker ---------------------------------------------------------------------------

    def check_asked(self) -> None:
        """Every minute: reminders for exactly now, and snoozed ones that are due again."""
        now = utcnow()
        tasks = self.db.scalars(select(Task).where(Task.user_id == self.user.id, *_to_remind(now))).all()
        for task in tasks:
            at = task.remind_at.astimezone(zone(self.user))  # type: ignore[union-attr]
            self.send(
                ReminderKind.asked, f"asked:{task.id}:{int(at.timestamp())}", task.title,
                f"You asked to be reminded at {at:%H:%M}.", task.id,
            )
        self.db.execute(
            update(Reminder)
            .where(Reminder.user_id == self.user.id, Reminder.snoozed_until <= now)
            .values(snoozed_until=None, read_at=None, created_at=now)
        )
        self.db.commit()

    def check_schedule(self) -> None:
        """Every minute: what starts soon, and what has slipped."""
        planner, now = PlannerService(self.db, self.user), utcnow()
        planner.detect_missed()
        plan = planner.active(local_day(self.user))
        for block in plan.blocks if plan else []:
            soon = now <= block.starts_at <= now + timedelta(minutes=5)
            if block.kind == BlockKind.task and block.status == BlockStatus.scheduled and soon:
                at = block.starts_at.astimezone(zone(self.user)).strftime("%H:%M")
                self.send(
                    ReminderKind.upcoming, f"upcoming:{block.id}", f"Up next: {block.title}",
                    f"Starts at {at}.", block.task_id,
                )
        if missed := planner.unrecovered():
            titles = list(dict.fromkeys(b.title for b in missed))
            self.send(
                ReminderKind.recovery, f"recovery:{missed[-1].id}",
                f"You missed {titles[0]}" if len(titles) == 1 else f"{len(titles)} tasks slipped",
                "Open your planner to find them a new time.",
            )

    def check_deadlines(self) -> None:
        now = utcnow()
        tasks = self.db.scalars(
            select(Task).where(
                Task.user_id == self.user.id, Task.status.in_(OPEN_STATUSES),
                Task.deadline > now, Task.deadline <= now + timedelta(hours=24),
            )
        )
        for task in tasks:
            hours = (task.deadline - now).total_seconds() / 3600  # type: ignore[operator]
            if task.repeat and hours > 2:
                continue  # a daily task would announce itself again as soon as it is finished
            stage = "2h" if hours <= 2 else "24h"
            due = task.deadline.astimezone(zone(self.user)).strftime("%a %H:%M")  # type: ignore[union-attr]
            # The deadline is part of the key, so moving it re-arms the reminder.
            key = f"deadline:{task.id}:{stage}:{int(task.deadline.timestamp())}"  # type: ignore[union-attr]
            self.send(ReminderKind.deadline, key, f"Due soon: {task.title}", f"Due {due}.", task.id)

    def check_promises(self) -> None:
        """Once, when what someone else promised was due and the user has not ticked it off."""
        now = utcnow()
        for c in CommitmentService(self.db, self.user).open():
            if c.due_at and c.due_at <= now:
                due = c.due_at.astimezone(zone(self.user)).strftime("%a %H:%M")
                self.send(
                    ReminderKind.promise, f"promise:{c.id}", f"Has {c.person} done it?",
                    f"{c.what} was due {due}. Tick it off, or send a reminder.",
                )

    def check_ins(self) -> None:
        prefs, today = self.user.preferences, local_day(self.user)
        now = utcnow().astimezone(zone(self.user))
        minutes = now.hour * 60 + now.minute
        opens = prefs.work_start.hour * 60 + prefs.work_start.minute
        closes = prefs.work_end.hour * 60 + prefs.work_end.minute
        if opens <= minutes < opens + 60:
            planned = PlannerService(self.db, self.user).active(today)
            body = "Your plan is ready." if planned else "What would make today a good day?"
            self.send(ReminderKind.morning, f"morning:{today}", "Good morning", body)
            if today.weekday() == 0:
                s = ProductivityService(self.db, self.user).summary(days=8)
                focus = f"{s['focus_minutes'] // 60}h {s['focus_minutes'] % 60}m"
                done = f"{s['tasks_completed']} tasks finished and {focus} of focus."
                body = f"{done} See what slipped and plan the days ahead."
                self.send(ReminderKind.weekly, f"weekly:{today}", "Your week in review", body)
        if closes <= minutes < closes + 60:
            t = ProductivityService(self.db, self.user).summary(days=1)["today"]
            body = f"You finished {t['tasks_completed']} of {t['tasks_planned']} tasks today."
            if not t["tasks_planned"]:
                body = "Nothing was planned today. Set up tomorrow in a minute."
            self.send(ReminderKind.evening, f"evening:{today}", "How did today go?", body)

    def focus_overrun(self, session_id: uuid.UUID, title: str | None) -> None:
        self.send(
            ReminderKind.focus, f"focus:{session_id}", "We closed a focus session for you",
            f"{title or 'Your session'} ran an hour past its end.",
        )


def _to_remind(now: datetime) -> tuple:
    seconds = cast(func.floor(func.extract("epoch", Task.remind_at)), BigInteger)
    sent = exists().where(
        Reminder.task_id == Task.id, Reminder.kind == ReminderKind.asked,
        Reminder.dedupe_key == func.concat("asked:", Task.id, ":", seconds),
    )
    return Task.status.in_(OPEN_STATUSES), Task.remind_at <= now, Task.remind_at > now - LATE, ~sent


def users_to_remind(db: Session) -> set[uuid.UUID]:
    now = utcnow()
    asked = db.scalars(select(Task.user_id).where(*_to_remind(now)).distinct())
    return {*asked, *db.scalars(select(Reminder.user_id).where(Reminder.snoozed_until <= now).distinct())}


def users_with_due_blocks(db: Session) -> Sequence[uuid.UUID]:
    """Only wake up users whose schedule changes in this minute."""
    now = utcnow()
    return db.scalars(
        select(DailyPlan.user_id)
        .join(ScheduledTask)
        .where(
            DailyPlan.status == PlanStatus.active, ScheduledTask.status == BlockStatus.scheduled,
            ScheduledTask.kind == BlockKind.task, ScheduledTask.starts_at <= now + timedelta(minutes=5),
        )
        .distinct()
    ).all()
