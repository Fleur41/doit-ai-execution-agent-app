"""Turns a saved web page into one task: what to do with it, how long that takes and by when."""

import json
import logging
import math
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.agents.prompts import LINK_PROMPT
from app.core.clock import utcnow, zone
from app.models import User
from app.schemas.tasks import TaskCreate
from app.services.ai.photo import deadline_of
from app.services.links.reader import Unreadable, WebPage, clean, read_page, site
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
CATEGORY = "Links"  # so that saved pages can be found together
WORDS_PER_MINUTE = 200

_TEXT = {"type": "string"}
_MAYBE = {"anyOf": [_TEXT, {"type": "null"}]}
_FIELDS = {"title": _TEXT, "summary": _TEXT, "minutes": {"type": "integer"}, "day": _MAYBE, "time": _MAYBE}
SCHEMA = {"type": "object", "properties": _FIELDS, "required": list(_FIELDS), "additionalProperties": False}


class _Idea(BaseModel):
    title: str
    summary: str = ""
    minutes: int = 10
    day: str | None = None
    time: str | None = None


@dataclass
class SavedPage:
    task: TaskCreate
    opened: bool
    by_ai: bool


def save_page(sarvam: SarvamService, user: User, url: str, title: str = "") -> SavedPage:
    """`title` is what the app that shared the page calls it. A page that cannot be opened is saved all the same."""
    url = clean(url)
    try:
        page, opened = read_page(url), True
    except Unreadable:
        page, opened = WebPage(), False
    page.title = page.title or " ".join(title.split())[:200]
    reading = max(5, min(120, math.ceil(page.words / WORDS_PER_MINUTE / 5) * 5))
    idea = _ask(sarvam, user, url, page, reading) if opened and (page.text or page.summary) else None
    if idea is None:
        name = page.title or site(url)
        plain = TaskCreate(
            title=f"Read: {name[:180]}", description=page.summary, category=CATEGORY, link=url,
            estimated_minutes=reading if page.text else 10,
        )
        return SavedPage(plain, opened, False)
    task = TaskCreate(
        title=idea.title.strip()[:200], description=idea.summary.strip()[:1000], category=CATEGORY, link=url,
        estimated_minutes=max(5, min(240, round(idea.minutes / 5) * 5)), deadline=_future(idea, user),
    )
    return SavedPage(task, opened, True)


def _future(idea: _Idea, user: User):
    # Midnight is what the model writes when the page gives no time. It would be a day early.
    time = None if (idea.time or "").startswith("00:00") else idea.time
    due = deadline_of(idea.day, time, user)
    return due if due and due > utcnow() else None


def _ask(sarvam: SarvamService, user: User, url: str, page: WebPage, reading: int) -> _Idea | None:
    today = utcnow().astimezone(zone(user)).date()
    about = {
        "today": f"{today:%A} {today}", "site": site(url), "title": page.title, "description": page.summary,
        "facts": page.facts, "minutes_to_read": reading, "text": page.text,
    }
    messages = [
        {"role": "system", "content": LINK_PROMPT}, {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
    ]
    try:
        idea = _Idea.model_validate_json(sarvam.chat(messages, schema=SCHEMA, max_tokens=900).text)
        return idea if sum(c.isalnum() for c in idea.title) >= 2 else None
    except (AIUnavailable, ValidationError) as exc:
        log.warning("page saved without the AI: %s", type(exc).__name__)
        return None
