"""Sums up a document, and finds what the user has to do because of it."""

import json
import logging
import re
from datetime import timedelta

from pydantic import BaseModel, ValidationError

from app.agents.prompts import DOCUMENT_PROMPT
from app.core.clock import utcnow, zone
from app.models import User
from app.schemas.planner import TaskDraft
from app.services.ai.goal_planner import tidy
from app.services.ai.photo import AHEAD, MAX_TASKS, deadline_of
from app.services.ai.promises import LANGUAGES
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
MAX_READ = 48_000  # characters that go to the model at once

_TEXT = {"type": "string"}
_MAYBE = {"anyOf": [_TEXT, {"type": "null"}]}
_TASK = {
    "title": _TEXT, "source": _TEXT, "minutes": {"type": "integer"},
    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]}, "day": _MAYBE, "time": _MAYBE,
}


def _object(fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


SCHEMA = _object({
    "title": _TEXT, "summary": _TEXT, "points": {"type": "array", "maxItems": 8, "items": _TEXT},
    "tasks": {"type": "array", "maxItems": MAX_TASKS, "items": _object(_TASK)},
})


class _Todo(BaseModel):
    title: str
    source: str = ""
    minutes: int = 30
    priority: str = "medium"
    day: str | None = None
    time: str | None = None


class _Read(BaseModel):
    title: str = ""
    summary: str
    points: list[str] = []
    tasks: list[_Todo] = []


class InDocument(BaseModel):
    title: str
    text: str  # the summary and the main points, ready to show
    tasks: list[TaskDraft]
    whole: bool  # false: it was too long, and only its beginning was summed up


def sum_up(sarvam: SarvamService, user: User, name: str, text: str) -> InDocument:
    today = utcnow().astimezone(zone(user)).date()
    days = [today + timedelta(n) for n in range(AHEAD)]
    about = {
        "today": f"{today:%A} {today}", "calendar": [f"{d:%A} {d}" for d in days],
        "file": name, "text": text[:MAX_READ],
    }
    prompt = DOCUMENT_PROMPT.format(language=LANGUAGES.get(user.preferences.language, "English"))
    messages = [
        {"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
    ]
    read = _ask(sarvam, messages)
    points = "\n".join(f"- {p.strip()}" for p in read.points[:8] if p.strip())
    todo = [t for t in read.tasks if sum(c.isalnum() for c in t.title) >= 2][:MAX_TASKS]
    return InDocument(
        title=read.title.strip()[:80] or name[:80], text="\n\n".join(filter(None, [read.summary.strip(), points])),
        tasks=tidy([_draft(n, t, text, user) for n, t in enumerate(todo, 1)]) if todo else [],
        whole=len(text) <= MAX_READ,
    )


def _ask(sarvam: SarvamService, messages: list[dict]) -> _Read:
    for attempt in range(2):
        answer = sarvam.chat(messages, schema=SCHEMA, max_tokens=4096).text
        try:
            return _Read.model_validate_json(answer[answer.find("{") : answer.rfind("}") + 1])
        except ValidationError as exc:
            log.warning("unusable answer about a document (attempt %s): %s", attempt + 1, exc.error_count())
    raise AIUnavailable("I could not make sense of that document. Please try again.")


def _draft(n: int, t: _Todo, text: str, user: User) -> TaskDraft:
    due = deadline_of(t.day, t.time, user)
    source = " ".join(t.source.split())[:500]
    really = source and _bare(source) in _bare(text)  # a made-up quote must not look like proof
    return TaskDraft(
        ref=str(n), title=t.title.strip()[:200], description=f"From the document: “{source}”" if really else "",
        priority=t.priority if t.priority in ("low", "medium", "high", "urgent") else "medium",
        estimated_minutes=max(5, min(240, round(t.minutes / 5) * 5)), deadline=due if due and due > utcnow() else None,
    )


def _bare(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())
