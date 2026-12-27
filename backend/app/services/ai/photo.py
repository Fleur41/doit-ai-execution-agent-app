"""Finds the tasks in a photo, such as a handwritten list or a whiteboard."""

import json
import logging
import re
from datetime import date, datetime, timedelta

from pydantic import BaseModel, ValidationError

from app.agents.prompts import PHOTO_PROMPT
from app.core.clock import utcnow, zone
from app.core.errors import AppError
from app.models import User
from app.schemas.planner import TaskDraft
from app.services.ai.goal_planner import tidy
from app.services.ai.promises import time_of
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
MAX_PHOTO_BYTES = 6 * 1024 * 1024  # Sarvam takes 10 MB, in which a photo is a third larger
MAX_TASKS = 12  # as many as one suggestion can hold
AHEAD = 14  # days of the calendar that goes along, for words such as "Friday"

_TEXT = {"type": "string"}
_MAYBE = {"anyOf": [_TEXT, {"type": "null"}]}
_TASK = {
    "written": _TEXT, "mark": {"type": "string", "enum": ["none", "ticked", "crossed_out"]}, "title": _TEXT,
    "steps": {"type": "array", "maxItems": 20, "items": _TEXT}, "minutes": {"type": "integer"},
    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]}, "day": _MAYBE, "time": _MAYBE,
}


def _object(fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


SCHEMA = _object({"goal": _TEXT, "tasks": {"type": "array", "maxItems": 40, "items": _object(_TASK)}})


class _Line(BaseModel):
    written: str = ""
    title: str
    mark: str = "none"
    steps: list[str] = []
    minutes: int = 30
    priority: str = "medium"
    day: str | None = None
    time: str | None = None


class _Seen(BaseModel):
    goal: str = ""
    tasks: list[_Line]


class InPhoto(BaseModel):
    goal: str
    tasks: list[TaskDraft]
    left_out: list[str]  # titles that did not fit
    done: int  # lines that were already ticked off


def photo_type(data: bytes) -> str | None:
    """By its first bytes: what a file says about itself cannot be trusted."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return "image/webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def read_photo(sarvam: SarvamService, user: User, photo: bytes) -> InPhoto:
    if len(photo) > MAX_PHOTO_BYTES:
        raise AppError("That photo is too large. The limit is 6 MB.", code="photo_too_large")
    mime = photo_type(photo)
    if mime is None:
        raise AppError("Choose a photo in the JPEG, PNG or WebP format.", code="bad_photo")
    seen = _ask(sarvam, user, photo, mime)
    lines = [t for t in seen.tasks if sum(c.isalnum() for c in t.title) >= 2]
    todo = [t for t in lines if t.mark not in ("ticked", "crossed_out")]
    if not todo:
        raise AppError(
            "Everything in that photo is already ticked off." if lines else
            "I found nothing to do in that photo. Try one where the writing is large and sharp.", code="no_tasks",
        )
    return InPhoto(
        goal=seen.goal.strip()[:80], done=len(lines) - len(todo), left_out=[t.title.strip() for t in todo[MAX_TASKS:]],
        tasks=tidy([_draft(n, t, user) for n, t in enumerate(todo[:MAX_TASKS], 1)]),
    )


def _ask(sarvam: SarvamService, user: User, photo: bytes, mime: str) -> _Seen:
    today = utcnow().astimezone(zone(user)).date()
    calendar = [today + timedelta(days=n) for n in range(AHEAD)]
    context = json.dumps({"today": f"{today:%A} {today}", "calendar": [f"{d:%A} {d}" for d in calendar]})
    for attempt in range(2):
        text = sarvam.look(photo, mime, PHOTO_PROMPT, context, schema=SCHEMA)
        try:
            return _Seen.model_validate_json(text[text.find("{") : text.rfind("}") + 1])
        except ValidationError as exc:
            log.warning("unusable answer about a photo (attempt %s): %s", attempt + 1, exc.error_count())
    raise AIUnavailable("I could not make sense of that photo. Please try again.")


def _plain(text: str) -> str:
    """Without the bullet, and with real arrows: the model sometimes writes one as "$\\rightarrow$"."""
    text = re.sub(r"\$?\\(?:right|long|Right)\w*arrow\$?", "→", text)
    return re.sub(r"^\s*[-–•*☐☑]\s+", "", text).strip()


def _draft(n: int, t: _Line, user: User) -> TaskDraft:
    title, written = _plain(t.title)[:200], _plain(t.written)[:500]
    return TaskDraft(
        ref=str(n), title=title, description=f"From the photo: “{written}”" if written else "",
        priority=t.priority if t.priority in ("low", "medium", "high", "urgent") else "medium",
        estimated_minutes=max(5, min(240, round(t.minutes / 5) * 5)), deadline=deadline_of(t.day, t.time, user),
        steps=_steps(t.steps),
    )


def _steps(steps: list[str]) -> list[str]:
    """A task holds eight steps. A longer shopping list shares them, so that nothing is lost."""
    steps = [s.strip() for s in steps if s.strip()]
    if len(steps) <= 8:
        return [s[:200] for s in steps]
    size = -(-len(steps) // 8)
    return [", ".join(steps[i : i + size])[:200] for i in range(0, len(steps), size)]


def deadline_of(day: str | None, time: str | None, user: User) -> datetime | None:
    try:
        return datetime.combine(date.fromisoformat((day or "")[:10]), time_of(time), zone(user))
    except ValueError:
        return None
