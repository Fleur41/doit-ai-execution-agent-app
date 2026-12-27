"""Finds tasks, projects and meetings by words that someone remembers. Every word has to be in there somewhere."""

import re
from collections.abc import Sequence
from typing import Any

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models import Recording, Task, TaskStep, User
from app.models.enums import OPEN_STATUSES
from app.services.projects.service import ProjectService

TASKS, MEETINGS = 30, 10
AROUND = 60  # characters on each side of the word in an excerpt


class SearchService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def find(self, text: str) -> dict[str, Any]:
        words = list(dict.fromkeys(text.replace("\0", " ").split()))
        if not words:
            return {"tasks": [], "projects": [], "meetings": [], "excerpts": {}, "more": False}
        tasks, more_tasks = self._tasks(words)
        meetings, more_meetings = self._meetings(words)
        found = [
            (t.id, t.title, [t.description, *(s.title for s in t.steps), t.link or "", t.output]) for t in tasks
        ] + [(m.id, m.title, [m.minutes, m.transcript]) for m in meetings]
        excerpts = {str(id_): text for id_, title, fields in found if (text := excerpt(words, title, fields))}
        return {
            "tasks": tasks, "meetings": meetings, "excerpts": excerpts, "more": more_tasks or more_meetings,
            "projects": [
                p for p in ProjectService(self.db, self.user).list()
                if all(w.lower() in p["name"].lower() for w in words)
            ],
        }

    def _tasks(self, words: Sequence[str]) -> tuple[list[Task], bool]:
        stmt = select(Task).where(Task.user_id == self.user.id)
        for w in words:
            stmt = stmt.where(
                Task.title.icontains(w, autoescape=True) | Task.description.icontains(w, autoescape=True)
                | Task.link.icontains(w, autoescape=True) | Task.output.icontains(w, autoescape=True)
                | Task.steps.any(TaskStep.title.icontains(w, autoescape=True))
            )
        order = (
            case((Task.status.in_(OPEN_STATUSES), 0), else_=1), _title_first(Task.title, words),
            Task.completed_at.desc(), Task.deadline.asc().nulls_last(), Task.id,
        )
        rows = self.db.scalars(stmt.order_by(*order).limit(200)).all()
        # A repeating task leaves a finished one behind each time. The latest stands for all that are the same.
        same = {(t.title, t.output) if t.repeat and t.status not in OPEN_STATUSES else t.id: t for t in reversed(rows)}
        kept = {t.id for t in same.values()}
        tasks = [t for t in rows if t.id in kept]
        return tasks[:TASKS], len(tasks) > TASKS or len(rows) == 200

    def _meetings(self, words: Sequence[str]) -> tuple[Sequence[Recording], bool]:
        stmt = select(Recording).where(Recording.user_id == self.user.id)
        for w in words:
            stmt = stmt.where(
                Recording.title.icontains(w, autoescape=True) | Recording.minutes.icontains(w, autoescape=True)
                | Recording.transcript.icontains(w, autoescape=True)
            )
        order = (_title_first(Recording.title, words), Recording.started_at.desc())
        rows = self.db.scalars(stmt.order_by(*order).limit(MEETINGS + 1)).all()
        return rows[:MEETINGS], len(rows) > MEETINGS


def _title_first(title: Any, words: Sequence[str]) -> Any:
    return case(*((~title.icontains(w, autoescape=True), 1) for w in words), else_=0)


def excerpt(words: Sequence[str], title: str, fields: Sequence[str]) -> str:
    """The place with the words that the title does not have, or nothing if it has them all."""
    missing = [re.compile(re.escape(w), re.IGNORECASE) for w in words if w.lower() not in title.lower()]
    best = max(fields, key=lambda f: sum(bool(p.search(f)) for p in missing), default="") if missing else ""
    text = " ".join(re.sub(r"[*#|]+", " ", best).split())
    first = next((m for p in missing if (m := p.search(text))), None)
    if first is None:
        return ""
    start, end = max(0, first.start() - AROUND), min(len(text), first.end() + AROUND)
    if start and " " in text[start:first.start()]:
        start = text.index(" ", start) + 1  # whole words only
    if end < len(text) and " " in text[first.end():end]:
        end = text.rindex(" ", first.end(), end)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")
