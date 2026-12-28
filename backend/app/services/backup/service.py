"""Everything the user has in DOIT, as one zip file: a complete copy for programs, and tasks and meetings to read."""

import csv
import io
import json
import re
import zipfile
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, undefer

from app.core.clock import utcnow, zone
from app.db.base import Entity
from app.models import (
    Commitment,
    Conversation,
    DailyPlan,
    FocusSession,
    Message,
    ProductivityMetric,
    Project,
    Recording,
    Task,
    User,
)
from app.schemas.auth import UserOut

VERSION = 1
INTERNAL = {"user_id", "client_id", "job_id", "claimed_at"}  # means nothing outside this server
# Passwords, sign-ins and the access to Google are left out on purpose.
READ_ME = """This is your copy of everything you have in DOIT, made on {when}.

tasks.csv         Your tasks. Opens in Excel, Numbers or Google Sheets.
meetings          The minutes of each meeting, and what was said.
doit-backup.json  All of it, also your projects, plans, focus sessions and conversations, for other programs.

Your password and your access to Google are not in here. The rest is private, so keep this file in a safe place.
"""
COLUMNS = (
    "Title", "Status", "Priority", "Category", "Project", "Due", "Minutes", "Finished", "Repeats", "Link", "Notes",
    "Steps", "Written by DOIT",
)


class BackupService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def file(self) -> bytes:
        tasks, projects, meetings = self._all(Task), self._all(Project), self._all(Recording)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("Read me.txt", READ_ME.format(when=self._when(utcnow())))
            archive.writestr("tasks.csv", self._csv(tasks, {p.id: p.name for p in projects}))
            taken = set[str]()
            for m in meetings:
                archive.writestr(f"meetings/{_name(m, self._when(m.started_at)[:10], taken)}", self._meeting(m))
            archive.writestr("doit-backup.json", json.dumps(
                self._everything(tasks, projects, meetings), ensure_ascii=False, indent=1, default=str,
            ))
        return out.getvalue()

    def _everything(
        self, tasks: Sequence[Task], projects: Sequence[Project], meetings: Sequence[Recording]
    ) -> dict[str, Any]:
        said: dict[Any, list[dict]] = {}
        for m in self._all(Message):
            said.setdefault(m.conversation_id, []).append(_row(m))
        return {
            "doit_backup": VERSION, "created_at": _plain(utcnow()),
            "user": UserOut.model_validate(self.user).model_dump(mode="json", exclude={"id"}),
            "projects": [_row(p) for p in projects],
            "tasks": [
                _row(t) | {"steps": [_row(s) for s in t.steps], "depends_on": [str(d.id) for d in t.depends_on]}
                for t in tasks
            ],
            "plans": [_row(p) | {"blocks": [_row(b) for b in p.blocks]} for p in self._all(DailyPlan)],
            "focus_sessions": [
                _row(f) | {"interruptions": [_row(i) for i in f.interruptions]} for f in self._all(FocusSession)
            ],
            "days": [_row(d) for d in self._all(ProductivityMetric)],
            "meetings": [_row(m) for m in meetings],
            "promises": [_row(c) for c in self._all(Commitment)],
            "conversations": [_row(c) | {"messages": said.get(c.id, [])} for c in self._all(Conversation)],
        }

    def _all[T: Entity](self, model: type[T]) -> Sequence[T]:
        mine = select(model).where(model.user_id == self.user.id)  # type: ignore[attr-defined]
        return self.db.scalars(mine.options(undefer("*")).order_by(model.created_at, model.id)).all()

    def _csv(self, tasks: Sequence[Task], projects: dict[Any, str]) -> str:
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(COLUMNS)
        for t in tasks:
            steps = "\n".join(f"[{'x' if s.is_done else ' '}] {s.title}" for s in t.steps)
            sheet.writerow(_cell(v) for v in (
                t.title, t.status.replace("_", " "), t.priority, t.category, projects.get(t.project_id, ""),
                self._when(t.deadline), t.estimated_minutes, self._when(t.completed_at), t.repeat, t.link,
                t.description, steps, t.output,
            ))
        return "\ufeff" + out.getvalue()  # without this sign, Excel garbles Hindi and other scripts

    def _meeting(self, m: Recording) -> str:
        parts = [m.title, self._when(m.started_at), m.minutes, m.transcript and f"What was said\n\n{m.transcript}"]
        return "\n\n".join(p for p in parts if p) + "\n"

    def _when(self, at: datetime | None) -> str:
        return f"{at.astimezone(zone(self.user)):%Y-%m-%d %H:%M}" if at else ""


def _row(entity: Entity) -> dict[str, Any]:
    names = (c.key for c in inspect(type(entity)).column_attrs)
    return {name: _plain(getattr(entity, name)) for name in names if name not in INTERNAL}


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _cell(value: Any) -> Any:
    """A spreadsheet runs text that starts like this as a formula, and titles can come from a web page or a meeting."""
    return f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value or ""


def _name(meeting: Recording, day: str, taken: set[str]) -> str:
    title = " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", meeting.title).split()).strip(" .")[:80] or "Meeting"
    name, n = f"{day} {title}", 1
    while name.lower() in taken:
        n += 1
        name = f"{day} {title} ({n})"
    taken.add(name.lower())
    return f"{name}.txt"
