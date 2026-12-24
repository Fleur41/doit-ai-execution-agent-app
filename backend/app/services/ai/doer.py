"""Does the part of a task that can be done in writing: the email, the questions, the notes, the checklist."""

import json
import uuid

from sqlalchemy.orm import Session

from app.agents.prompts import WORK_PROMPT
from app.core.clock import utcnow, zone
from app.models import Task, User
from app.services.sarvam.client import SarvamService
from app.services.tasks.service import TaskService

MAX_OUTPUT = 12_000


class TaskDoer:
    def __init__(self, db: Session, user: User, sarvam: SarvamService):
        self.db, self.user, self.sarvam = db, user, sarvam

    def run(self, request: str, task_id: uuid.UUID | None = None, previous: str = "", *, commit: bool = True) -> str:
        """Writes the work and saves it on the task, if there is one. Nothing is ever sent to anyone."""
        task: Task | None = TaskService(self.db, self.user).get(task_id) if task_id else None
        context = {
            "today": f"{utcnow().astimezone(zone(self.user)):%A, %d %B %Y}",
            "name": self.user.full_name,
            "request": request,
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
        output = self.sarvam.chat(messages, max_tokens=8192).text[:MAX_OUTPUT]
        if task:
            task.output = output
            self.db.flush()
            if commit:
                self.db.commit()
        return output
