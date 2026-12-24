"""Does the part of a task that can be done in writing: the email, the questions, the notes, the checklist."""

import json
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.prompts import TOO_MANY_BLANKS, WORK_PROMPT
from app.core.clock import local_day, utcnow, zone
from app.models import DailyPlan, ScheduledTask, Task, User
from app.models.enums import BlockKind, BlockStatus, PlanStatus
from app.repositories.tasks import TaskRepository
from app.services.sarvam.client import AIUnavailable, SarvamService
from app.services.tasks.service import TaskService

MAX_OUTPUT = 12_000
MAX_BLANKS = 3  # with more than this, it is a form to fill in and not finished work
ASK = "QUESTIONS:"


@dataclass
class Work:
    text: str = ""
    questions: list[str] = field(default_factory=list)  # what DOIT must know before it can write this


def blanks(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\[[^\[\]\n]{2,60}\]", text)))[:8]


def _questions(answer: str) -> list[str]:
    head, found, rest = answer.partition(ASK)
    if not found or head.strip():
        return []
    lines = [re.sub(r"^\s*(?:[-•*]|\d+[.)])\s*", "", line).strip() for line in rest.splitlines()]
    return [line[:300] for line in lines if line][:3]


class TaskDoer:
    def __init__(self, db: Session, user: User, sarvam: SarvamService):
        self.db, self.user, self.sarvam = db, user, sarvam

    def run(
        self, request: str, task_id: uuid.UUID | None = None, previous: str = "",
        *, may_ask: bool = True, commit: bool = True,
    ) -> Work:
        """Writes the work and saves it on the task, if there is one. Nothing is ever sent to anyone.

        Without the facts it needs, it returns questions instead, and saves nothing."""
        task: Task | None = TaskService(self.db, self.user).get(task_id) if task_id else None
        context = {
            "today": f"{utcnow().astimezone(zone(self.user)):%A, %d %B %Y}",
            "name": self.user.full_name,
            "request": request,
            "may_ask": may_ask,
            "their_tasks": self._tasks(task_id),
            "their_schedule": self._schedule(),
            "previous_version": ((task.output if task else "") or previous)[:MAX_OUTPUT],
        }
        if task:
            context["task"] = {
                "title": task.title, "description": task.description, "steps": [s.title for s in task.steps],
            }
        self.db.commit()  # never hold a transaction open while waiting for the model
        messages = [
            {"role": "system", "content": WORK_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        output = self._write(messages)
        if may_ask and not _questions(output) and len(blanks(output)) > MAX_BLANKS:
            messages += [{"role": "assistant", "content": output}, {"role": "user", "content": TOO_MANY_BLANKS}]
            output = self._write(messages)
        if questions := _questions(output):
            return Work(questions=questions)
        if task:
            task.output = output
            self.db.flush()
            if commit:
                self.db.commit()
        return Work(output)

    def _write(self, messages: list[dict[str, str]]) -> str:
        try:
            answer = self.sarvam.chat(messages, max_tokens=8192)
        except AIUnavailable:  # now and then the model thinks until its time or its tokens run out
            answer = self.sarvam.chat(messages, max_tokens=8192, reason=False)
        return answer.text[:MAX_OUTPUT]

    def _tasks(self, own: uuid.UUID | None) -> list[dict[str, object]]:
        tz = zone(self.user)
        return [
            {
                "title": t.title, "priority": t.priority, "minutes": t.estimated_minutes,
                "due": f"{t.deadline.astimezone(tz):%A %d %B, %H:%M}" if t.deadline else None,
            }
            for t in TaskRepository(self.db, self.user.id).open(limit=25) if t.id != own
        ]

    def _schedule(self) -> list[str]:
        tz = zone(self.user)
        rows = self.db.scalars(
            select(ScheduledTask).join(DailyPlan).where(
                DailyPlan.user_id == self.user.id, DailyPlan.status == PlanStatus.active,
                DailyPlan.plan_date >= local_day(self.user), ScheduledTask.kind == BlockKind.task,
                ScheduledTask.status == BlockStatus.scheduled, ScheduledTask.ends_at > utcnow(),
            ).order_by(ScheduledTask.starts_at).limit(30)
        )
        return [
            f"{b.starts_at.astimezone(tz):%A %d %B, %H:%M} to {b.ends_at.astimezone(tz):%H:%M}: {b.title}" for b in rows
        ]
