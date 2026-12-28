"""Puts back what a backup has and the account does not. Nothing that is here already is changed or removed."""

import json
import zipfile
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Any, BinaryIO
from uuid import UUID, uuid4, uuid5

from pydantic import ValidationError
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import local_day
from app.core.errors import AppError
from app.db.base import Entity
from app.models import (
    Commitment,
    Conversation,
    DailyPlan,
    FocusInterruption,
    FocusSession,
    Message,
    ProductivityMetric,
    Project,
    Recording,
    ScheduledTask,
    Task,
    TaskStep,
    User,
    task_dependencies,
)
from app.models.enums import BlockKind, FocusStatus, PlanStatus, RecordingStatus, TaskStatus
from app.schemas.backup import Backup, RestoreOut, Row, SavedPlan, SavedTask
from app.services.backup.service import VERSION
from app.services.productivity.service import ProductivityService
from app.services.projects.service import MAX_PROJECTS

MAX_BYTES = 60 * 1024 * 1024
MAX_UNPACKED = 150 * 1024 * 1024  # a small zip can unpack to a huge file
INSIDE = "doit-backup.json"
ONE = {
    "tasks": "task", "projects": "project", "meetings": "meeting", "conversations": "conversation",
    "promises": "promise", "days with a plan": "day with a plan", "focus sessions": "focus session",
    "days of progress": "day of progress",
}
NOT_A_BACKUP = "This is not a DOIT backup, or the file is damaged."


def read(file: BinaryIO) -> Backup:
    """The zip file, or the JSON file from it: some browsers unpack a zip by themselves."""
    try:
        if file.seek(0, 2) > MAX_BYTES:
            raise AppError("This file is too large to be restored.", code="too_large")
        file.seek(0)
        if zipfile.is_zipfile(file):
            file.seek(0)
            with zipfile.ZipFile(file) as archive, archive.open(INSIDE) as inside:
                text = inside.read(MAX_UNPACKED + 1)
        else:
            file.seek(0)
            text = file.read()
        if len(text) > MAX_UNPACKED:
            raise AppError("This file is too large to be restored.", code="too_large")
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(v := data.get("doit_backup"), int) and v > VERSION:
            raise AppError("This backup is from a newer DOIT. Update this one first.", code="newer_backup")
        return Backup.model_validate(data)
    except (zipfile.BadZipFile, KeyError, ValueError, RecursionError, NotImplementedError, RuntimeError, OSError,
            EOFError, ValidationError) as exc:
        raise AppError(NOT_A_BACKUP, code="not_a_backup") from exc


class RestoreService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.added: dict[str, int] = {}
        self.kept = 0

    def run(self, backup: Backup, *, save: bool) -> RestoreOut:
        """Without `save` it does the same and then takes it all back, so the preview is what will happen."""
        self.db.execute(select(User.id).where(User.id == self.user.id).with_for_update())  # one at a time
        try:
            self._restore(backup)
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppError(NOT_A_BACKUP, code="not_a_backup") from exc
        except AppError:
            self.db.rollback()
            raise
        if save:
            self.db.commit()
        else:
            self.db.rollback()
        adds = [f"{n:,} {ONE[name] if n == 1 else name}" for name in ONE if (n := self.added.get(name, 0))]
        return RestoreOut(made_at=backup.created_at, adds=adds, kept=self.kept)

    def _restore(self, b: Backup) -> None:
        today = local_day(self.user)
        projects = self._projects(b)
        tasks, new_tasks = self._new(Task, b.tasks)
        self._tasks(new_tasks, tasks, projects)
        self._count("tasks", new_tasks, b.tasks)

        plans = self._plans(b.plans, tasks, {t.id for t in new_tasks}, today)

        ids, sessions = self._new(FocusSession, b.focus_sessions)
        for s in sessions:
            self.db.add(FocusSession(
                id=ids[s.id], user_id=self.user.id, task_id=tasks.get(s.task_id),
                # One that was running when the backup was made has long ended.
                status=FocusStatus.completed if s.status == FocusStatus.active else s.status,
                ended_at=s.ended_at or s.started_at,
                interruptions=[FocusInterruption(**i.model_dump()) for i in s.interruptions],
                **s.model_dump(include={
                    "created_at", "planned_minutes", "break_minutes", "started_at", "paused_seconds",
                    "focused_seconds", "break_seconds",
                }),
            ))
        self._count("focus sessions", sessions, b.focus_sessions)

        ready = [m for m in b.meetings if m.status == RecordingStatus.ready]
        ids, meetings = self._new(Recording, ready)
        for m in meetings:
            self.db.add(Recording(**self._own(m, ids), client_id=uuid4(), job_id=""))
        self._count("meetings", meetings, ready)

        ids, promises = self._new(Commitment, b.promises)
        self.db.add_all(Commitment(**self._own(p, ids)) for p in promises)
        self._count("promises", promises, b.promises)

        ids, talks = self._new(Conversation, b.conversations)
        self.db.add_all(Conversation(**self._own(c, ids, "messages")) for c in talks)
        self.db.flush()
        for c in talks:
            self.db.add_all(
                Message(user_id=self.user.id, conversation_id=ids[c.id], **m.model_dump()) for m in c.messages
            )
        self._count("conversations", talks, b.conversations)
        self.db.flush()

        finished = [t.completed_at for t in new_tasks if t.completed_at] + [s.started_at for s in sessions]
        self._days(b, {local_day(self.user, at) for at in finished} | plans)

    def _projects(self, b: Backup) -> dict[UUID, UUID]:
        ids, new = self._new(Project, b.projects)
        mine = self.db.execute(select(func.lower(Project.name), Project.id).where(Project.user_id == self.user.id))
        by_name = dict(mine.tuples().all())
        added = []
        for p in new:
            if (same := by_name.get(p.name.lower())) is not None:
                ids[p.id] = same  # its tasks join the project that has this name now
                continue
            by_name[p.name.lower()] = ids[p.id]
            added.append(p)
        if added and len(by_name) > MAX_PROJECTS:
            raise AppError(f"You can have up to {MAX_PROJECTS} projects.", code="too_many_projects")
        self.db.add_all(Project(**self._own(p, ids)) for p in added)
        self.db.flush()
        self._count("projects", added, b.projects)
        return ids

    def _tasks(self, new: Sequence[SavedTask], ids: dict[UUID, UUID], projects: dict[UUID, UUID]) -> None:
        rows = {}
        for t in new:
            done = t.status == TaskStatus.completed
            fields = self._own(t, ids, "steps", "depends_on", "previous_id") | {
                "project_id": projects.get(t.project_id) if t.project_id else None,
                "completed_at": (t.completed_at or t.created_at) if done else None,
                "done_days": [d.isoformat() for d in t.done_days],
                # These two get their day from the deadline when a task is saved, so they are never stored.
                "repeat": t.repeat if t.deadline and t.repeat not in ("weekly", "monthly") else None,
            }
            rows[t.id] = Task(**fields, steps=[TaskStep(**s.model_dump()) for s in t.steps])
        self.db.add_all(rows.values())
        self.db.flush()
        mine = select(Task.previous_id).where(Task.user_id == self.user.id, Task.previous_id.is_not(None))
        followed = set(self.db.scalars(mine))
        needs = []
        for t in new:
            before = ids.get(t.previous_id) if t.previous_id else None
            if before and before != ids[t.id] and before not in followed:
                rows[t.id].previous_id = before
                followed.add(before)
            wanted = {ids[d] for d in t.depends_on if d in ids} - {ids[t.id]}
            needs += [{"task_id": ids[t.id], "depends_on_id": d} for d in wanted]
        self.db.flush()
        if needs:
            self.db.execute(insert(task_dependencies), needs)

    def _plans(self, saved: Sequence[SavedPlan], tasks: dict[UUID, UUID], new: set[UUID], today: date) -> set[date]:
        """Only days without a plan. What is still ahead also needs all its tasks to be new, or they would be twice."""
        active = [p for p in saved if p.status == PlanStatus.active]
        ids, plans = self._new(DailyPlan, active)
        taken = set(self.db.scalars(
            select(DailyPlan.plan_date).where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active
            )
        ))
        added = []
        for p in plans:
            blocks = [b for b in p.blocks if b.ends_at > b.starts_at]
            blocks = [b for b in blocks if b.kind == BlockKind.rest or b.task_id in tasks]
            planned = {b.task_id for b in blocks if b.kind == BlockKind.task}
            if p.plan_date in taken or not planned or (p.plan_date >= today and not planned <= new):
                continue
            taken.add(p.plan_date)
            added.append(p)
            self.db.add(DailyPlan(
                **self._own(p, ids, "blocks"),
                blocks=[
                    ScheduledTask(**b.model_dump(exclude={"task_id"}), task_id=(
                        tasks[b.task_id] if b.kind == BlockKind.task and b.task_id else None
                    ))
                    for b in blocks
                ],
            ))
        self._count("days with a plan", added, active)
        self.db.flush()
        return {p.plan_date for p in added}

    def _days(self, b: Backup, touched: set[date]) -> None:
        known = set(self.db.scalars(select(ProductivityMetric.day).where(ProductivityMetric.user_id == self.user.id)))
        new = {d.day: d for d in b.days if d.day not in known}
        self.db.add_all(ProductivityMetric(user_id=self.user.id, **d.model_dump()) for d in new.values())
        self.added["days of progress"] = len(new)
        self.db.flush()
        for day in touched & known:  # a day that is here got something more
            ProductivityService(self.db, self.user).refresh_day(day)

    def _new[R: Row](self, model: type[Entity], rows: Sequence[R]) -> tuple[dict[UUID, UUID], list[R]]:
        """The id that each row has here, and the rows that are not here yet.

        A row keeps its id. If another account on this server has it, it gets one that is the same every time, so
        that restoring twice adds nothing twice.
        """
        unique = {r.id: r for r in rows}
        other = {id_: uuid5(self.user.id, str(id_)) for id_ in unique}
        owners = self._owners(model, [*unique, *other.values()])
        ids, new = {}, []
        for id_, row in unique.items():
            mine = [i for i in (id_, other[id_]) if owners.get(i) == self.user.id]
            ids[id_] = mine[0] if mine else other[id_] if id_ in owners else id_
            if not mine:
                new.append(row)
        return ids, new

    def _owners(self, model: Any, ids: Sequence[UUID]) -> dict[UUID, UUID]:
        found: dict[UUID, UUID] = {}
        for n in range(0, len(ids), 5000):
            found |= dict(self.db.execute(
                select(model.id, model.user_id).where(model.id.in_(ids[n:n + 5000]))
            ).tuples().all())
        return found

    def _own(self, row: Row, ids: dict[UUID, UUID], *without: str) -> dict[str, Any]:
        return row.model_dump(exclude={"id", *without}) | {"id": ids[row.id], "user_id": self.user.id}

    def _count(self, name: str, added: Sequence[Any], all_: Iterable[Row]) -> None:
        self.added[name] = len(added)
        self.kept += len({r.id for r in all_}) - len(added)
