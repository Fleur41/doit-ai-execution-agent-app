"""Turns a sentence into structured task drafts with Sarvam 105B structured output."""

import json
import logging
from datetime import datetime

from pydantic import Field, ValidationError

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


class GoalPlanner:
    def __init__(self, sarvam: SarvamService):
        self.sarvam = sarvam

    def decompose(self, user: User, request: str, available_minutes: int | None) -> list[TaskDraft]:
        now = utcnow().astimezone(zone(user))
        context = {
            "now": now.isoformat(timespec="minutes"),
            "weekday": now.strftime("%A"),
            "available_minutes": available_minutes,
            "request": request,
        }
        messages = [
            {"role": "system", "content": DECOMPOSE_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        for attempt in range(2):
            answer = self.sarvam.chat(messages, schema=SCHEMA, max_tokens=8192)
            try:
                return tidy(_Plan.model_validate_json(answer.text).tasks)
            except ValidationError as exc:
                problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]]
                log.warning("invalid plan from model (attempt %s): %s", attempt + 1, problems)
                messages += [
                    {"role": "assistant", "content": answer.text},
                    {"role": "user", "content": "That did not match the schema. Fix: " + "; ".join(problems)},
                ]
        raise AIUnavailable("The assistant could not produce a valid plan.")
