import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, aliased

from app.core.clock import local_day, round_up, utcnow, zone
from app.core.errors import AppError, Conflict
from app.models import DailyPlan, FocusSession, ScheduledTask, Task, User
from app.models.enums import OPEN_STATUSES, BlockKind, BlockStatus, FocusStatus, PlanStatus, TaskSource
from app.repositories.base import get_owned
from app.repositories.tasks import TaskRepository
from app.schemas.planner import BusyTime, TaskDraft
from app.schemas.tasks import TaskCreate
from app.services.planner.engine import Item, Schedule, build_schedule, free_slots, order_items
from app.services.productivity.service import ProductivityService
from app.services.tasks.service import TaskService

STALE_AFTER = timedelta(minutes=15)


class PlannerService:
    def __init__(self, db: Session, user: User, busy: Sequence[BusyTime] = ()):
        self.db, self.user = db, user
        self.busy = [(b.starts_at, b.ends_at) for b in busy]
        self.tasks = TaskRepository(db, user.id)

    # --- reading ---------------------------------------------------------------------------------------

    def active(self, day: date) -> DailyPlan | None:
        return self._latest(day, PlanStatus.active)

    def day(self, day: date) -> dict:
        self.detect_missed()
        return {
            "day": day,
            "active": self.active(day),
            "proposal": self._latest(day, PlanStatus.proposed),
            "missed": self.unrecovered(),
        }

    def unrecovered(self) -> Sequence[ScheduledTask]:
        """Missed blocks from the last week whose task is still open and has no future slot."""
        later, later_plan = aliased(ScheduledTask), aliased(DailyPlan)
        rescheduled = exists().where(
            later.task_id == ScheduledTask.task_id, later.status == BlockStatus.scheduled,
            later.plan_id == later_plan.id, later_plan.status == PlanStatus.active,
        )
        return self.db.scalars(
            select(ScheduledTask)
            .join(DailyPlan)
            .join(Task, Task.id == ScheduledTask.task_id)
            .where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                DailyPlan.plan_date >= local_day(self.user) - timedelta(days=7),
                ScheduledTask.status == BlockStatus.missed, Task.status.in_(OPEN_STATUSES), ~rescheduled,
            )
            .order_by(ScheduledTask.starts_at)
        ).all()

    def free_time(self, day: date, minutes: int) -> list[tuple[datetime, datetime]]:
        """Gaps of at least `minutes` in the work hours of a day, around the calendar and the current plan."""
        prefs, tz = self.user.preferences, zone(self.user)
        start = self._start(datetime.combine(day, prefs.work_start, tz).astimezone(UTC))
        end = datetime.combine(day, prefs.work_end, tz).astimezone(UTC)
        plan = self.active(day)
        planned = [
            (b.starts_at, b.ends_at) for b in (plan.blocks if plan else [])
            if b.kind == BlockKind.task and b.status == BlockStatus.scheduled
        ]
        gaps = free_slots(start, end, self.busy + planned) if start < end else []
        return [(a, b) for a, b in gaps if b - a >= timedelta(minutes=minutes)]

    def prioritized(self) -> list[Task]:
        tasks = self.tasks.open()
        ordered, blocked = order_items(self._items(tasks), utcnow())
        by_key = {str(t.id): t for t in tasks}
        return [by_key[i.key] for i in [*ordered, *blocked]]

    # --- proposing (never touches the active plan) -------------------------------------------------------

    def preview(self, drafts: Sequence[TaskDraft], available: int, start: datetime | None = None) -> Schedule:
        """Schedule tasks that do not exist yet, around whatever is already committed."""
        start = self._start(start)
        current = self.active(local_day(self.user, start))
        items = [
            Item(d.ref, d.title, d.estimated_minutes, d.priority, d.deadline, frozenset(d.depends_on))
            for d in drafts
        ]
        return self._build(items, start, available, self._kept(current, set()))

    def propose(
        self,
        task_ids: Sequence[uuid.UUID] | None = None,
        available: int | None = None,
        start: datetime | None = None,
        reason: str = "",
        commit: bool = True,
    ) -> DailyPlan:
        tasks = self.tasks.many(task_ids) if task_ids is not None else list(self.tasks.open())
        tasks = [t for t in tasks if t.status in OPEN_STATUSES]
        if not tasks:
            raise AppError("There are no open tasks to plan.", code="nothing_to_plan")
        if start is None or available is None:
            default_start, default_minutes = self._default_window()
            start = start or default_start
            available = available or default_minutes
        start = self._start(start)
        day = local_day(self.user, start)
        current = self.active(day)
        kept = self._kept(current, {t.id for t in tasks})
        schedule = self._build(self._items(tasks), start, available, kept)
        if not any(b.kind == BlockKind.task for b in schedule.blocks):
            raise AppError(
                "Nothing fits in that time. Try a longer window or a shorter task.",
                code="nothing_fits", details=schedule.warnings,
            )
        self.db.execute(  # only the newest proposal for a day is on the table
            update(DailyPlan)
            .where(
                DailyPlan.user_id == self.user.id, DailyPlan.plan_date == day,
                DailyPlan.status == PlanStatus.proposed,
            )
            .values(status=PlanStatus.rejected)
        )
        blocks = [
            ScheduledTask(
                task_id=b.task_id, kind=b.kind, status=b.status, starts_at=b.starts_at, ends_at=b.ends_at
            )
            for b in kept
        ] + [
            ScheduledTask(
                task_id=uuid.UUID(b.key) if b.key else None, kind=b.kind, status=BlockStatus.scheduled,
                starts_at=b.starts_at, ends_at=b.ends_at,
            )
            for b in schedule.blocks
        ]
        plan = DailyPlan(
            user_id=self.user.id, plan_date=day, status=PlanStatus.proposed, available_minutes=available,
            reason=reason, warnings=schedule.warnings, replaces_id=current.id if current else None,
            blocks=sorted(blocks, key=lambda b: b.starts_at),
        )
        self.db.add(plan)
        self.db.flush()
        if commit:
            self.db.commit()
        self.db.refresh(plan)
        return plan

    def recover(self, available: int | None = None) -> DailyPlan:
        """Offer a new slot for everything missed, plus whatever is still ahead today."""
        self.detect_missed()
        missed = self.unrecovered()
        if not missed:
            raise AppError("You're on track. There is nothing to recover.", code="nothing_missed")
        start, minutes = (utcnow(), available) if available else self._default_window()
        ids = {b.task_id for b in missed}
        today = local_day(self.user)
        # Only reshuffle the rest of today if that is where the new slots go; otherwise it would be booked twice.
        if (plan := self.active(today)) and local_day(self.user, start) == today:
            ids |= {b.task_id for b in plan.blocks if b.task and b.task.status in OPEN_STATUSES}
        names = list(dict.fromkeys(b.title for b in missed))
        listed = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        return self.propose(list(ids), minutes, start, reason=f"New time for: {listed}.")  # type: ignore[arg-type]

    # --- deciding ----------------------------------------------------------------------------------------

    def approve(self, plan_id: uuid.UUID, *, commit: bool = True) -> DailyPlan:
        # Locking the user row serialises approvals, so two proposals cannot both win.
        self.db.execute(select(User.id).where(User.id == self.user.id).with_for_update())
        plan = get_owned(self.db, DailyPlan, self.user.id, plan_id, lock=True)
        if plan.status == PlanStatus.active:
            return plan
        if plan.status != PlanStatus.proposed:
            raise Conflict("This proposal is no longer available.", code="plan_closed")
        now = utcnow()
        current = self.active(plan.plan_date)
        upcoming = [b for b in plan.blocks if b.status == BlockStatus.scheduled and b.kind == BlockKind.task]
        late = bool(upcoming) and min(b.starts_at for b in upcoming) < now - STALE_AFTER
        if (current.id if current else None) != plan.replaces_id or (late and plan.created_at < now - STALE_AFTER):
            raise Conflict("Your day has changed since this was suggested. Ask for a new plan.", code="plan_stale")
        if current:
            current.status = PlanStatus.superseded
            self.db.flush()  # release the one-active-plan index before claiming it
        plan.status = PlanStatus.active
        for block in upcoming:
            if block.task and block.task.status not in OPEN_STATUSES:
                block.status = BlockStatus.completed
        self.db.flush()
        ProductivityService(self.db, self.user).refresh_day(plan.plan_date)
        if commit:
            self.db.commit()
        return plan

    def reject(self, plan_id: uuid.UUID) -> DailyPlan:
        plan = get_owned(self.db, DailyPlan, self.user.id, plan_id, lock=True)
        if plan.status == PlanStatus.proposed:
            plan.status = PlanStatus.rejected
            self.db.commit()
        return plan

    def create_from_drafts(self, drafts: Sequence[TaskDraft], available: int) -> tuple[list[Task], DailyPlan]:
        """Runs after approval: persist the tasks and activate their plan. The caller commits."""
        service = TaskService(self.db, self.user)
        items = [Item(d.ref, d.title, d.estimated_minutes, depends_on=frozenset(d.depends_on)) for d in drafts]
        ordered, blocked = order_items(items, utcnow())
        if blocked:
            raise AppError("These tasks depend on each other in a loop.", code="dependency_cycle")
        by_ref = {d.ref: d for d in drafts}
        created: dict[str, Task] = {}
        for item in ordered:  # dependencies first
            data = by_ref[item.key].model_dump(exclude={"ref", "depends_on"})
            data["depends_on"] = [created[ref].id for ref in by_ref[item.key].depends_on]
            created[item.key] = service.create(TaskCreate(**data), source=TaskSource.ai, commit=False)
        tasks = [created[d.ref] for d in drafts]
        plan = self.propose([t.id for t in tasks], available, utcnow(), "Planned with DOIT.", commit=False)
        return tasks, self.approve(plan.id, commit=False)

    # --- execution tracking --------------------------------------------------------------------------------

    def mark_missed(self, block_id: uuid.UUID) -> None:
        """The user says "I couldn't do this" without waiting for the slot to run out."""
        block = self.db.scalar(
            select(ScheduledTask)
            .join(DailyPlan)
            .where(
                ScheduledTask.id == block_id, DailyPlan.user_id == self.user.id,
                DailyPlan.status == PlanStatus.active, ScheduledTask.kind == BlockKind.task,
            )
        )
        if block is None or block.status == BlockStatus.completed:
            raise Conflict("This block can no longer be changed.", code="block_closed")
        for b in self.db.get_one(DailyPlan, block.plan_id).blocks:
            if b.task_id == block.task_id and b.status == BlockStatus.scheduled:
                b.status = BlockStatus.missed
        self.db.commit()

    def detect_missed(self) -> None:
        """Mark blocks whose time has passed, unless the user is focusing on that task right now."""
        focusing = select(FocusSession.task_id).where(
            FocusSession.user_id == self.user.id, FocusSession.status == FocusStatus.active,
            FocusSession.task_id.is_not(None),
        )
        plans = select(DailyPlan.id).where(
            DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active
        )
        self.db.execute(
            update(ScheduledTask)
            .where(
                ScheduledTask.plan_id.in_(plans), ScheduledTask.kind == BlockKind.task,
                ScheduledTask.status == BlockStatus.scheduled, ScheduledTask.ends_at < utcnow(),
                ScheduledTask.task_id.not_in(focusing),
            )
            .values(status=BlockStatus.missed)
        )
        self.db.commit()

    # --- helpers --------------------------------------------------------------------------------------------

    def _latest(self, day: date, status: PlanStatus) -> DailyPlan | None:
        return self.db.scalar(
            select(DailyPlan)
            .where(DailyPlan.user_id == self.user.id, DailyPlan.plan_date == day, DailyPlan.status == status)
            .order_by(DailyPlan.created_at.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )

    def _kept(self, current: DailyPlan | None, replanned: set[uuid.UUID]) -> list[ScheduledTask]:
        """History, and every commitment that is not being re-planned."""
        if current is None:
            return []
        now = utcnow()
        moving = any(b.task_id in replanned and b.status == BlockStatus.scheduled for b in current.blocks)
        return [
            b for b in current.blocks
            # Slots that were skipped or finished early are free again, so they are not history yet.
            if (b.status != BlockStatus.scheduled and b.starts_at <= now)
            or (b.kind == BlockKind.rest and (not moving or b.ends_at <= now))
            or (b.kind == BlockKind.task and b.status == BlockStatus.scheduled and b.task_id not in replanned)
        ]

    def _items(self, tasks: Sequence[Task]) -> list[Item]:
        spent = self.tasks.focused_minutes([t.id for t in tasks])
        return [
            Item(
                key=str(t.id), title=t.title, priority=t.priority, deadline=t.deadline,
                minutes=max(5, t.estimated_minutes - spent.get(t.id, 0)),
                depends_on=frozenset(str(d.id) for d in t.depends_on if d.status in OPEN_STATUSES),
            )
            for t in tasks
        ]

    def _build(
        self, items: Sequence[Item], start: datetime, available: int, kept: Sequence[ScheduledTask]
    ) -> Schedule:
        prefs = self.user.preferences
        return build_schedule(
            items, start=start, available_minutes=available,
            focus_minutes=prefs.focus_minutes, break_minutes=prefs.break_minutes,
            busy=self.busy + [(b.starts_at, b.ends_at) for b in kept if b.status == BlockStatus.scheduled],
        )

    @staticmethod
    def _start(start: datetime | None) -> datetime:
        return round_up(max(start or utcnow(), utcnow()))

    def _default_window(self) -> tuple[datetime, int]:
        """From now to the end of the work day, or tomorrow's work day once today is over."""
        prefs, tz, now = self.user.preferences, zone(self.user), utcnow()
        today = local_day(self.user)
        opens = datetime.combine(today, prefs.work_start, tz)
        closes = datetime.combine(today, prefs.work_end, tz)
        if (plan := self.active(today)) and plan.blocks:
            closes = max(closes, plan.blocks[-1].ends_at)  # the user already chose to work later
        start = max(now, opens)
        if (closes - start) < timedelta(minutes=30):
            tomorrow = today + timedelta(days=1)
            start = datetime.combine(tomorrow, prefs.work_start, tz)
            closes = datetime.combine(tomorrow, prefs.work_end, tz)
        return start, min(960, int((closes - round_up(start)).total_seconds() // 60))
