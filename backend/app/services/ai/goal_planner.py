"""Turns a sentence into structured task drafts with Sarvam 105B structured output."""

import json
import logging
from datetime import datetime, timedelta

from pydantic import Field, ValidationError, field_validator

from app.agents.prompts import DECOMPOSE_PROMPT
from app.core.clock import utcnow, zone
from app.models import User
from app.schemas.common import StrictInput
from app.schemas.planner import TaskDraft
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")

_TASK = {
    "ref": {"type": "string", "description": "Short unique id: t1, t2, …"},
    "title": {"type": "string", "description": "Starts with a verb, under 80 characters"},
    "description": {"type": "string"},
    "category": {"type": "string", "description": "One word, such as Career, Study, Health, Home"},
    "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]},
    "estimated_minutes": {"type": "integer", "minimum": 5, "maximum": 480},
    "deadline": {"type": ["string", "null"], "description": "ISO 8601 with offset, only if the user gave one"},
    "steps": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
    "depends_on": {"type": "array", "items": {"type": "string"}, "description": "refs that must finish first"},
}
SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array", "minItems": 1, "maxItems": 12,
            "items": {
                "type": "object", "properties": _TASK, "required": list(_TASK), "additionalProperties": False,
            },
        }
    },
    "required": ["tasks"],
    "additionalProperties": False,
}


class _Plan(StrictInput):
    tasks: list[TaskDraft] = Field(min_length=1, max_length=12)

    @field_validator("tasks")
    @classmethod
    def _real_titles(cls, tasks: list[TaskDraft]) -> list[TaskDraft]:
        if any(sum(c.isalpha() for c in t.title) < 2 for t in tasks):
            raise ValueError("every task needs a real title, not a placeholder")
        return tasks


def drop_invented_deadlines(drafts: list[TaskDraft], available: int | None) -> list[TaskDraft]:
    """ "I have three hours" sometimes comes back as a deadline three hours from now on every task."""
    if available is None:
        return drafts
    end = utcnow() + timedelta(minutes=available)
    slack = timedelta(minutes=10)
    return [
        d.model_copy(update={"deadline": None}) if d.deadline and abs(d.deadline - end) <= slack else d for d in drafts
    ]


def tidy(drafts: list[TaskDraft], now: datetime | None = None) -> list[TaskDraft]:
    """Repair what a schema cannot express: unique refs, real dependencies, deadlines in the future."""
    now = now or utcnow()
    seen: dict[str, TaskDraft] = {}
    for draft in drafts:
        if draft.ref not in seen:
            seen[draft.ref] = draft
    return [
        d.model_copy(
            update={
                "depends_on": [r for r in dict.fromkeys(d.depends_on) if r in seen and r != d.ref],
                "deadline": d.deadline if d.deadline and d.deadline > now else None,
            }
        )
        for d in seen.values()
    ]


def _work_minutes(user: User, available: int | None) -> int | None:
    """What is left of the available time once breaks are taken out."""
    if available is None:
        return None
    focus, rest = user.preferences.focus_minutes, user.preferences.break_minutes
    return available * focus // (focus + rest) // 5 * 5


class GoalPlanner:
    def __init__(self, sarvam: SarvamService):
        self.sarvam = sarvam

    def decompose(self, user: User, request: str, available_minutes: int | None, days: int = 1) -> list[TaskDraft]:
        now = utcnow().astimezone(zone(user))
        context = {
            "now": now.isoformat(timespec="minutes"),
            "weekday": now.strftime("%A"),
            "work_minutes": _work_minutes(user, available_minutes and available_minutes * days),
            "days": days,
            "request": request,
        }
        messages = [
            {"role": "system", "content": DECOMPOSE_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        for attempt in range(2):
            answer = self.sarvam.chat(messages, schema=SCHEMA, max_tokens=8192)
            try:
                drafts = _Plan.model_validate_json(answer.text).tasks
                return tidy(drop_invented_deadlines(drafts, available_minutes))
            except ValidationError as exc:
                problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]]
                log.warning("invalid plan from model (attempt %s): %s", attempt + 1, problems)
                messages += [
                    {"role": "assistant", "content": answer.text},
                    {"role": "user", "content": "That did not match the schema. Fix: " + "; ".join(problems)},
                ]
        raise AIUnavailable("The assistant could not produce a valid plan.")
