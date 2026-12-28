import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.orm import Session, aliased

from app.core.clock import day_bounds, local_day, round_up, utcnow, zone
from app.core.errors import AppError, Conflict
from app.models import DailyPlan, FocusSession, ScheduledTask, Task, User
from app.models.enums import OPEN_STATUSES, BlockKind, BlockStatus, FocusStatus, PlanStatus, TaskSource, TaskStatus
from app.repositories.base import get_owned
from app.repositories.tasks import TaskRepository
from app.schemas.planner import BusyTime, TaskDraft
from app.schemas.tasks import TaskCreate
from app.services.planner.engine import Item, Schedule, build_schedule, free_slots, order_items, spread
from app.services.productivity.service import ProductivityService
from app.services.tasks.service import TaskService

STALE_AFTER = timedelta(minutes=15)
Window = tuple[datetime, int]  # start, minutes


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

    def marks(self, start: date, end: date) -> list[dict]:
        planned = dict(self.db.execute(
            select(DailyPlan.plan_date, func.count(ScheduledTask.task_id.distinct()))
            .join(ScheduledTask)
            .where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                DailyPlan.plan_date.between(start, end), ScheduledTask.kind == BlockKind.task,
            )
            .group_by(DailyPlan.plan_date)
        ).tuples().all())
        deadlines = self.db.scalars(
            select(Task.deadline).where(
                Task.user_id == self.user.id, Task.status.in_(OPEN_STATUSES),
                Task.deadline >= day_bounds(self.user, start)[0], Task.deadline < day_bounds(self.user, end)[1],
            )
        )
        due = Counter(local_day(self.user, at) for at in deadlines if at)
        return [{"day": d, "planned": planned.get(d, 0), "due": due[d]} for d in sorted(planned.keys() | due.keys())]

    def week(self, start: date) -> list[dict]:
        """Seven days side by side: what is planned on each, and what is due."""
        self.detect_missed()
        days = [start + timedelta(days=n) for n in range(7)]
        plans = {
            p.plan_date: p for p in self.db.scalars(
                select(DailyPlan).where(
                    DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                    DailyPlan.plan_date.between(days[0], days[-1]),
                )
            )
        }
        due: dict[date, list[Task]] = {}
        tasks = self.db.scalars(
            select(Task).where(
                Task.user_id == self.user.id, Task.status != TaskStatus.cancelled,
                Task.deadline >= day_bounds(self.user, days[0])[0], Task.deadline < day_bounds(self.user, days[-1])[1],
            ).order_by(Task.deadline, Task.id)
        )
        for task in tasks:
            due.setdefault(local_day(self.user, task.deadline), []).append(task)
        return [
            {
                "day": d, "due": due.get(d, []),
                "blocks": [b for b in plans[d].blocks if b.kind == BlockKind.task] if d in plans else [],
            }
            for d in days
        ]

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
        tasks = self._due_by(self.tasks.open(), local_day(self.user))
        ordered, blocked = order_items(self._items(tasks), utcnow())
        by_key = {str(t.id): t for t in tasks}
        return [by_key[i.key] for i in [*ordered, *blocked]]

    # --- proposing (never touches the active plan) -------------------------------------------------------

    @staticmethod
    def draft_items(drafts: Sequence[TaskDraft]) -> list[Item]:
        return [
            Item(d.ref, d.title, d.estimated_minutes, d.priority, d.deadline, frozenset(d.depends_on))
            for d in drafts
        ]

    def preview(self, drafts: Sequence[TaskDraft], available: int, start: datetime | None = None) -> Schedule:
        """Schedule tasks that do not exist yet, around whatever is already committed."""
        start = self._start(start)
        current = self.active(local_day(self.user, start))
        items = self.draft_items(drafts)
        return self._build(items, start, available, self._kept(current, set()))

    def windows(self, days: int, available: int | None = None, first: date | None = None) -> list[Window]:
        """Work hours of the coming days. Today counts only if there is still a good part of it left."""
        prefs, tz, now, today = self.user.preferences, zone(self.user), utcnow(), local_day(self.user)

        def window(day: date) -> Window:
            opens = datetime.combine(day, prefs.work_start, tz).astimezone(UTC)
            closes = datetime.combine(day, prefs.work_end, tz).astimezone(UTC)
            start = opens if opens > now else self._start(None)
            left = int((closes - start).total_seconds() // 60)
            return start, min(available or 960, 960, left)

        if first is None or first <= today:
            first = today if window(today)[1] >= min(120, available or 120) else today + timedelta(days=1)
        return [window(first + timedelta(days=n)) for n in range(days)]

    def preview_days(self, items: Sequence[Item], windows: Sequence[Window]) -> list[Schedule]:
        """One schedule per day. What does not fit on a day moves on to the next."""
        moving = {uuid.UUID(i.key) for i in items if len(i.key) == 36}
        schedules: list[Schedule] = []
        carried: list[Item] = []
        placed: set[str] = set()
        for (start, minutes), share in zip(windows, spread(items, windows), strict=True):
            todo = [replace(i, depends_on=i.depends_on - placed) for i in [*carried, *share]]
            kept = self._kept(self.active(local_day(self.user, start)), moving)
            schedule = self._build(todo, start, minutes, kept)
            left = {key for key, _ in schedule.unscheduled}
            carried = [i for i in todo if i.key in left]
            placed |= {i.key for i in todo} - left
            schedules.append(schedule)
        for schedule in schedules[:-1]:  # left out of one day only: not worth a warning
            schedule.warnings = schedule.warnings[: len(schedule.warnings) - len(schedule.unscheduled)]
            schedule.unscheduled = []
        return schedules

    def _in_order(self, task_ids: Sequence[uuid.UUID]) -> list[Task]:
        """Equal tasks are planned in the order given, so that an approved plan matches its preview."""
        place = {id_: n for n, id_ in enumerate(task_ids)}
        return sorted(self.tasks.many(task_ids), key=lambda t: place[t.id])

    def _due_by(self, tasks: Sequence[Task], day: date) -> list[Task]:
        """A repeating task waits for its day: finishing today's must not put tomorrow's in its place."""
        return [t for t in tasks if not (t.repeat and t.deadline) or local_day(self.user, t.deadline) <= day]

    def open_items(self, task_ids: Sequence[uuid.UUID] | None, until: date) -> list[Item]:
        tasks = self._in_order(task_ids) if task_ids is not None else self._due_by(self.tasks.open(), until)
        return self._items([t for t in tasks if t.status in OPEN_STATUSES])

    def use_days(self, task_ids: Sequence[uuid.UUID], windows: Sequence[Window], reason: str) -> list[DailyPlan]:
        """Runs after approval: spread the tasks and activate one plan per day. The caller commits."""
        windows = [w for w in windows if w[1] >= 10 and w[0] + timedelta(minutes=w[1]) > utcnow()]
        if not windows or not (items := self.open_items(task_ids, local_day(self.user, windows[-1][0]))):
            raise AppError("These days or tasks are no longer open. Ask for a new plan.", code="nothing_to_plan")
        schedules, moving = self.preview_days(items, windows), {uuid.UUID(i.key) for i in items}
        plans, before = [], set[str]()
        for (start, minutes), schedule in zip(windows, schedules, strict=True):
            keys = list(dict.fromkeys(b.key for b in schedule.blocks if b.key))
            if keys:
                plan = self.propose(
                    [uuid.UUID(k) for k in keys], minutes, start, reason, commit=False, moving=moving, before=before
                )
                plans.append(self.approve(plan.id, commit=False))
            before |= set(keys)
        if not plans:
            raise AppError("Nothing fits in those days. Try longer days or shorter tasks.", code="nothing_fits")
        return plans

    def propose(
        self,
        task_ids: Sequence[uuid.UUID] | None = None,
        available: int | None = None,
        start: datetime | None = None,
        reason: str = "",
        commit: bool = True,
        moving: set[uuid.UUID] | None = None,  # tasks whose present slots are given up, also if not planned here
        before: set[str] | None = None,  # tasks that an earlier day takes care of
    ) -> DailyPlan:
        if start is None or available is None:
            default_start, default_minutes = self._default_window()
            start = start or default_start
            available = available or default_minutes
        start = self._start(start)
        day = local_day(self.user, start)
        tasks = self._in_order(task_ids) if task_ids is not None else self._due_by(self.tasks.open(), day)
        tasks = [t for t in tasks if t.status in OPEN_STATUSES]
        if not tasks:
            raise AppError("There are no open tasks to plan.", code="nothing_to_plan")
        current = self.active(day)
        kept = self._kept(current, {t.id for t in tasks} | (moving or set()))
        items = [replace(i, depends_on=i.depends_on - (before or set())) for i in self._items(tasks)]
        schedule = self._build(items, start, available, kept)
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
        self._free_other_days(plan, {b.task_id for b in upcoming if b.task_id})
        ProductivityService(self.db, self.user).refresh_day(plan.plan_date)
        if commit:
            self.db.commit()
        return plan

    def _free_other_days(self, plan: DailyPlan, task_ids: set[uuid.UUID]) -> None:
        """A task that moved to this day must not stay booked on another one."""
        others = self.db.scalars(
            select(DailyPlan).where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active, DailyPlan.id != plan.id,
                DailyPlan.plan_date >= local_day(self.user),
            )
        ).all()
        now = utcnow()
        for other in others:
            ahead = [b for b in other.blocks if b.status == BlockStatus.scheduled and b.starts_at > now]
            gone = [b for b in ahead if b.kind == BlockKind.task and b.task_id in task_ids]
            if not gone:
                continue
            if not any(b.kind == BlockKind.task and b not in gone for b in ahead):
                gone = ahead  # breaks alone make no plan
            self.db.execute(delete(ScheduledTask).where(ScheduledTask.id.in_([b.id for b in gone])))
            self.db.expire(other)
            ProductivityService(self.db, self.user).refresh_day(other.plan_date)

    def reject(self, plan_id: uuid.UUID) -> DailyPlan:
        plan = get_owned(self.db, DailyPlan, self.user.id, plan_id, lock=True)
        if plan.status == PlanStatus.proposed:
            plan.status = PlanStatus.rejected
            self.db.commit()
        return plan

    def create_from_drafts(
        self, drafts: Sequence[TaskDraft], available: int, days: int = 1, first: date | None = None,
        project_id: uuid.UUID | None = None,
    ) -> tuple[list[Task], list[DailyPlan]]:
        """Runs after approval: persist the tasks and activate their plans. The caller commits."""
        service = TaskService(self.db, self.user)
        items = [Item(d.ref, d.title, d.estimated_minutes, depends_on=frozenset(d.depends_on)) for d in drafts]
        ordered, blocked = order_items(items, utcnow())
        if blocked:
            raise AppError("These tasks depend on each other in a loop.", code="dependency_cycle")
        by_ref = {d.ref: d for d in drafts}
        created: dict[str, Task] = {}
        for item in ordered:  # dependencies first
            data = by_ref[item.key].model_dump(exclude={"ref", "depends_on", "due_words"})
            data["depends_on"] = [created[ref].id for ref in by_ref[item.key].depends_on]
            data["project_id"] = project_id
            created[item.key] = service.create(TaskCreate(**data), source=TaskSource.ai, commit=False)
        tasks = [created[d.ref] for d in drafts]
        ids, reason = [t.id for t in tasks], "Planned with DOIT."
        if days > 1:
            return tasks, self.use_days(ids, self.windows(days, available, first), reason)
        plan = self.propose(ids, available, utcnow(), reason, commit=False)
        return tasks, [self.approve(plan.id, commit=False)]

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
                earliest=self._its_day(t),
            )
            for t in tasks
        ]

    def _its_day(self, task: Task) -> datetime | None:
        repeats = task.repeat and task.deadline
        return day_bounds(self.user, local_day(self.user, task.deadline))[0] if repeats else None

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
