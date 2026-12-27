"""Finds tasks, projects, meetings and conversations by words that someone remembers.

Every word has to be in there somewhere.
"""

import re
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import case, exists, or_, select
from sqlalchemy.orm import Session

from app.models import Conversation, Message, Recording, Task, TaskStep, User
from app.models.enums import OPEN_STATUSES, MessageRole
from app.services.projects.service import ProjectService

TASKS, MEETINGS, CONVERSATIONS = 30, 10, 10
AROUND = 60  # characters on each side of the word in an excerpt


class SearchService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user

    def find(self, text: str) -> dict[str, Any]:
        words = list(dict.fromkeys(text.replace("\0", " ").split()))
        if not words:
            nothing: dict[str, Any] = {k: [] for k in ("tasks", "projects", "meetings", "conversations")}
            return nothing | {"excerpts": {}, "places": {}, "more": False}
        tasks, more_tasks = self._tasks(words)
        meetings, more_meetings = self._meetings(words)
        conversations, more_conversations = self._conversations(words)
        found = [
            (t.id, t.title, [t.description, *(s.title for s in t.steps), t.link or "", t.output]) for t in tasks
        ] + [(m.id, m.title, [m.minutes, m.transcript]) for m in meetings]
        excerpts = {str(id_): text for id_, title, fields in found if (text := excerpt(words, title, fields))}
        said, places = self._said(words, conversations)
        excerpts |= said
        return {
            "tasks": tasks, "meetings": meetings, "conversations": conversations, "excerpts": excerpts,
            "places": places,
            "more": more_tasks or more_meetings or more_conversations,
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

    def _conversations(self, words: Sequence[str]) -> tuple[Sequence[Conversation], bool]:
        stmt = select(Conversation).where(Conversation.user_id == self.user.id)
        for w in words:
            said = Message.conversation_id == Conversation.id, Message.content.icontains(w, autoescape=True)
            stmt = stmt.where(Conversation.title.icontains(w, autoescape=True) | exists().where(*said))
        order = (_title_first(Conversation.title, words), Conversation.updated_at.desc())
        rows = self.db.scalars(stmt.order_by(*order).limit(CONVERSATIONS + 1)).all()
        return rows[:CONVERSATIONS], len(rows) > CONVERSATIONS

    def _said(
        self, words: Sequence[str], conversations: Sequence[Conversation]
    ) -> tuple[dict[str, str], dict[str, uuid.UUID]]:
        """What was said with the words in it, by whom, and in which message.

        That is the message with the most of them, or else the latest.
        """
        excerpts, places = {}, {}
        for c in conversations:
            missing = [w for w in words if w.lower() not in c.title.lower()]
            if not missing:
                continue
            stmt = select(Message.id, Message.role, Message.content).where(
                Message.conversation_id == c.id, or_(*(Message.content.icontains(w, autoescape=True) for w in missing))
            )
            rows = self.db.execute(stmt.order_by(Message.created_at.desc()).limit(100)).all()
            if best := max(rows, key=lambda m: sum(w.lower() in m.content.lower() for w in missing), default=None):
                who = "You" if best.role == MessageRole.user else "DOIT"
                excerpts[str(c.id)] = f"{who}: {excerpt(missing, '', [best.content])}"
                places[str(c.id)] = best.id
        return excerpts, places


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
