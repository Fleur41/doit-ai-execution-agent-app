"""Everything the model can do. Each tool validates its arguments and acts only for the signed-in user.

`auto` tools run at once: they read, or do something small the user asked for and can undo.
`approval` tools only build a preview; `execute` runs later, when the user approves.
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.clock import local_day, utcnow
from app.core.errors import AppError
from app.models import DailyPlan, User
from app.models.enums import OPEN_STATUSES, TaskSource, TaskStatus
from app.schemas.agent import ApproveIn, CalendarEvent
from app.schemas.common import AwareDatetime, StrictInput, Title
from app.schemas.focus import FocusStart
from app.schemas.planner import BlockOut, Busy, BusyTime, PlanOut, TaskDraft
from app.schemas.tasks import TaskCreate, TaskOut, TaskUpdate
from app.services.ai.doer import TaskDoer
from app.services.ai.goal_planner import GoalPlanner, tidy
from app.services.focus.service import FocusService
from app.services.google.client import GoogleService, is_email
from app.services.planner.engine import Schedule
from app.services.planner.service import PlannerService
from app.services.productivity.service import ProductivityService
from app.services.sarvam.client import SarvamService
from app.services.tasks.service import TaskService


@dataclass
class Context:
    db: Session
    user: User
    sarvam: SarvamService
    calendar: list[CalendarEvent] | None = None  # None: the user has not connected a calendar
    approval: ApproveIn = field(default_factory=ApproveIn)
    execution_id: uuid.UUID | None = None
    last_work: str = ""  # the latest text written in this conversation, so that it can be revised

    @cached_property
    def google(self) -> GoogleService:
        return GoogleService(self.db, self.user)

    def busy(self) -> list[BusyTime]:
        return [BusyTime(starts_at=e.starts_at, ends_at=e.ends_at) for e in self.calendar or [] if not e.all_day]

    def planner(self) -> PlannerService:
        return PlannerService(self.db, self.user, self.busy())


@dataclass
class Proposal:
    summary: str
    arguments: dict[str, Any]  # exactly what `execute` receives on approval
    preview: dict[str, Any]


class NoArgs(StrictInput):
    pass


class PlanGoalsArgs(StrictInput):
    request: str = Field(min_length=3, max_length=4000, description="The user's goals, in their own words")
    available_minutes: int | None = Field(None, ge=10, le=960, description="Only if they said how long they have")


class PlanDrafts(StrictInput):
    tasks: list[TaskDraft] = Field(min_length=1, max_length=12)
    available_minutes: int = Field(ge=10, le=960)
    busy: Busy = []


class TaskRef(StrictInput):
    task_id: uuid.UUID


class UpdateTaskArgs(TaskUpdate):
    task_id: uuid.UUID


class ListTasksArgs(StrictInput):
    status: Literal["open", "completed", "all"] = "open"
    query: str | None = Field(None, max_length=100)


class DailyPlanArgs(StrictInput):
    available_minutes: int | None = Field(None, ge=10, le=960)
    start_at: AwareDatetime | None = Field(None, description="ISO 8601 with offset; omit to start now")
    task_ids: list[uuid.UUID] | None = Field(None, max_length=50, description="Omit to plan every open task")


class RescheduleArgs(StrictInput):
    task_id: uuid.UUID
    start_at: AwareDatetime = Field(description="New start, ISO 8601 with offset")


class PlanRef(StrictInput):
    plan_id: uuid.UUID


class DoWorkArgs(StrictInput):
    request: str = Field(
        min_length=3, max_length=4000,
        description="What to write, with every detail the user gave: names, dates, places, tone, language",
    )
    task_id: uuid.UUID | None = Field(None, description="The task this is for, if it is on their list")


class SendTextArgs(StrictInput):
    to: str = Field(min_length=1, max_length=100, description="Phone number, or the name as saved in their contacts")
    message: str = Field(min_length=1, max_length=1000, description="The whole text, ready to send")


class SendEmailArgs(StrictInput):
    to: str = Field("", max_length=200, description="Email address, or the name as saved in their contacts")
    subject: str = Field("", max_length=200)
    body: str | None = Field(None, max_length=8000, description="Omit to send the last text you wrote with do_work")


class MeetingArgs(StrictInput):
    title: Title
    starts_at: AwareDatetime = Field(description="ISO 8601 with offset")
    minutes: int = Field(30, ge=5, le=720)
    people: list[Title] = Field([], max_length=20, description="Who else takes part: email address if given, else name")
    place: str = Field("", max_length=200, description="Only if they said where, or gave a link")
    agenda: str = Field("", max_length=2000, description="Two to four short lines that fit the purpose")


class FreeTimeArgs(StrictInput):
    minutes: int = Field(30, ge=5, le=720)
    day: date | None = Field(None, description="Omit for today")


class SummaryArgs(StrictInput):
    days: int = Field(7, ge=1, le=90)


# --- helpers -------------------------------------------------------------------------------------------------


def dump(model: type[BaseModel], row: object) -> dict[str, Any]:
    return model.model_validate(row).model_dump(mode="json")


def brief(task: Any) -> dict[str, Any]:
    data = dump(TaskOut, task)
    keys = ("id", "title", "status", "priority", "estimated_minutes", "deadline")
    return {k: data[k] for k in keys}


def drafts_preview(args: PlanDrafts, schedule: Schedule) -> dict[str, Any]:
    blocks = [
        BlockOut(kind=b.kind, title=b.title, starts_at=b.starts_at, ends_at=b.ends_at).model_dump(mode="json")
        | {"ref": b.key}
        for b in schedule.blocks
    ]
    tasks = [t.model_dump(mode="json") for t in args.tasks]
    return {
        "type": "drafts", "tasks": tasks, "available_minutes": args.available_minutes, "blocks": blocks,
        "unscheduled": [key for key, _ in schedule.unscheduled], "warnings": schedule.warnings,
    }


def shorten_to_fit(planner: PlannerService, args: PlanDrafts, schedule: Schedule) -> tuple[PlanDrafts, Schedule]:
    """Models overshoot the time limit. Trim every estimate a little rather than drop one of the user's goals."""
    if not schedule.unscheduled:
        return args, schedule
    for percent in range(95, 45, -5):  # below half the estimate, leaving a task out is more honest
        tasks = [
            t.model_copy(update={"estimated_minutes": max(10, t.estimated_minutes * percent // 500 * 5)})
            if t.estimated_minutes > 10 else t
            for t in args.tasks
        ]
        shorter = args.model_copy(update={"tasks": tasks})
        fitted = planner.preview(tasks, args.available_minutes)
        if not fitted.unscheduled:
            fitted.warnings.append("Times were shortened a little so that everything fits.")
            return shorter, fitted
    return args, schedule


def propose_drafts(ctx: Context, drafts: list[TaskDraft], available: int | None) -> Proposal:
    if available is None:  # no limit given: allow for the work plus breaks
        available = min(960, max(30, int(sum(d.estimated_minutes for d in drafts) * 1.4)))
    args = PlanDrafts(tasks=drafts, available_minutes=available, busy=ctx.busy())
    planner = ctx.planner()
    args, schedule = shorten_to_fit(planner, args, planner.preview(args.tasks, available))
    count = len(drafts)
    summary = f"Create {count} task{'s' if count != 1 else ''} and add them to today's plan"
    return Proposal(summary, args.model_dump(mode="json"), drafts_preview(args, schedule))


def _plan_proposal(plan: DailyPlan, summary: str) -> Proposal:
    return Proposal(summary, {"plan_id": str(plan.id)}, {"type": "plan", "plan": dump(PlanOut, plan)})


# --- approval tools: propose, then execute ---------------------------------------------------------------------


def _propose_goals(ctx: Context, a: PlanGoalsArgs) -> Proposal:
    drafts = GoalPlanner(ctx.sarvam).decompose(ctx.user, a.request, a.available_minutes)
    return propose_drafts(ctx, drafts, a.available_minutes)


def _run_goals(ctx: Context, a: PlanDrafts) -> dict[str, Any]:
    tasks, plan = PlannerService(ctx.db, ctx.user, a.busy).create_from_drafts(tidy(a.tasks), a.available_minutes)
    return {"tasks": [brief(t) for t in tasks], "plan": dump(PlanOut, plan)}


def _propose_create(ctx: Context, a: TaskCreate) -> Proposal:
    data = a.model_dump(mode="json")
    return Proposal(f"Create “{a.title}”", data, {"type": "task", "task": data})


def _run_create(ctx: Context, a: TaskCreate) -> dict[str, Any]:
    return {"tasks": [brief(TaskService(ctx.db, ctx.user).create(a, source=TaskSource.ai, commit=False))]}


def _propose_update(ctx: Context, a: UpdateTaskArgs) -> Proposal:
    task = TaskService(ctx.db, ctx.user).get(a.task_id)
    changes = a.model_dump(mode="json", exclude_unset=True, exclude={"task_id"})
    before = {k: v for k, v in dump(TaskOut, task).items() if k in changes}
    return Proposal(
        f"Update “{task.title}”", {"task_id": str(a.task_id), **changes},
        {"type": "changes", "title": task.title, "before": before, "after": changes},
    )


def _run_update(ctx: Context, a: UpdateTaskArgs) -> dict[str, Any]:
    changes = TaskUpdate(**a.model_dump(exclude_unset=True, exclude={"task_id"}))
    return {"tasks": [brief(TaskService(ctx.db, ctx.user).update(a.task_id, changes, commit=False))]}


def _propose_delete(ctx: Context, a: TaskRef) -> Proposal:
    task = brief(TaskService(ctx.db, ctx.user).get(a.task_id))
    return Proposal(f"Delete “{task['title']}”", a.model_dump(mode="json"), {"type": "delete", "task": task})


def _run_delete(ctx: Context, a: TaskRef) -> dict[str, Any]:
    return {"deleted": TaskService(ctx.db, ctx.user).delete(a.task_id, commit=False)}


def _propose_day(ctx: Context, a: DailyPlanArgs) -> Proposal:
    planner = ctx.planner()
    plan = planner.propose(a.task_ids, a.available_minutes, a.start_at, "Suggested by DOIT.", commit=False)
    return _plan_proposal(plan, f"Use this plan for {plan.plan_date:%A, %d %B}")


def _propose_reschedule(ctx: Context, a: RescheduleArgs) -> Proposal:
    task = TaskService(ctx.db, ctx.user).get(a.task_id)
    minutes = min(960, int(task.estimated_minutes * 1.5) + 30)
    plan = ctx.planner().propose(
        [task.id], minutes, a.start_at, f"Move “{task.title}”.", commit=False
    )
    return _plan_proposal(plan, f"Move “{task.title}”")


def _run_plan(ctx: Context, a: PlanRef) -> dict[str, Any]:
    return {"plan": dump(PlanOut, ctx.planner().approve(a.plan_id, commit=False))}


# --- actions on the user's own phone or computer: approving opens or sends it there, and is recorded here --------


def _blanks(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\[[^\[\]\n]{2,60}\]", text)))[:8]


def _propose_text(ctx: Context, a: SendTextArgs) -> Proposal:
    if blanks := _blanks(a.message):
        raise AppError(f"Ask the user for {', '.join(blanks)} first. A text cannot contain blanks.")
    return Proposal(f"Text to {a.to}", a.model_dump(), {"type": "text", "to": a.to, "message": a.message})


def _propose_email(ctx: Context, a: SendEmailArgs) -> Proposal:
    subject, body = a.subject, a.body or ctx.last_work
    if not body:
        raise AppError("There is no text yet. Pass the body.")
    if body.startswith("Subject:"):
        first, _, body = body.partition("\n")
        subject = subject or first.removeprefix("Subject:").strip()
    args = SendEmailArgs(to=a.to, subject=subject[:200], body=body.strip()[:8000])
    blanks = _blanks(f"{subject} {body}")
    # With blanks left, it opens in their email app, where they can fill them in.
    google = ctx.google.can_send and not blanks
    preview = {"type": "email", **args.model_dump(), "blanks": blanks, "google": google}
    return Proposal(f"Email to {a.to}" if a.to else "Email", args.model_dump(), preview)


def _propose_meeting(ctx: Context, a: MeetingArgs) -> Proposal:
    if a.starts_at < utcnow():
        raise AppError("That time has passed. Suggest a later one.")
    ends_at = a.starts_at + timedelta(minutes=a.minutes)
    taken = [(e.title, e.starts_at, e.ends_at) for e in ctx.calendar or [] if not e.all_day]
    if plan := ctx.planner().active(local_day(ctx.user, a.starts_at)):
        planned = [b for b in plan.blocks if b.kind == "task" and b.status == "scheduled"]
        taken += [(b.title, b.starts_at, b.ends_at) for b in planned]
    conflicts = list(dict.fromkeys(t for t, start, end in taken if start < ends_at and end > a.starts_at))
    data = a.model_dump(mode="json")
    end = CalendarEvent(starts_at=a.starts_at, ends_at=ends_at).model_dump(mode="json")["ends_at"]
    preview = {"type": "meeting", **data, "ends_at": end, "conflicts": conflicts, "google": ctx.google.can_schedule}
    return Proposal(f"Meeting: {a.title}", data, preview | {"guests": [p for p in a.people if is_email(p)]})


def _on_device(ctx: Context, a: BaseModel) -> dict[str, Any]:
    return {"on_device": True}


def _run_email(ctx: Context, a: SendEmailArgs) -> dict[str, Any]:
    if not ctx.approval.google:
        return {"on_device": True}
    if blanks := _blanks(f"{a.subject} {a.body}"):
        raise AppError(f"Fill in {', '.join(blanks)} first.")
    to = (ctx.approval.to or a.to).strip()
    ctx.google.send_email(to, a.subject, a.body or "")
    return {"google": True, "to": to}


def _run_meeting(ctx: Context, a: MeetingArgs) -> dict[str, Any]:
    if not ctx.approval.google:
        return {"on_device": True}
    guests = [p for p in a.people if is_email(p)]
    others = [p for p in a.people if p not in guests]
    notes = "\n\n".join(filter(None, [a.agenda, f"With: {', '.join(others)}" if others else ""]))
    key = ctx.execution_id.hex  # type: ignore[union-attr]
    link = ctx.google.add_meeting(
        key, a.title, a.starts_at, a.starts_at + timedelta(minutes=a.minutes), a.place, notes, guests
    )
    return {"google": True, "link": link}


# --- auto tools ------------------------------------------------------------------------------------------------


def _list(ctx: Context, a: ListTasksArgs) -> dict[str, Any]:
    statuses = {"open": OPEN_STATUSES, "completed": (TaskStatus.completed,), "all": None}[a.status]
    rows, total = TaskService(ctx.db, ctx.user).repo.search(statuses=statuses, query=a.query, limit=30)
    return {"total": total, "tasks": [brief(t) for t in rows]}


def _prioritize(ctx: Context, a: NoArgs) -> dict[str, Any]:
    return {"in_order": [brief(t) for t in ctx.planner().prioritized()[:20]]}


def _focus(ctx: Context, a: FocusStart) -> dict[str, Any]:
    session = FocusService(ctx.db, ctx.user).start(a)
    return {"started": True, "task": session.task_title, "minutes": session.planned_minutes}


def _complete(ctx: Context, a: TaskRef) -> dict[str, Any]:
    return {"completed": TaskService(ctx.db, ctx.user).complete(a.task_id).title}


def _summary(ctx: Context, a: SummaryArgs) -> dict[str, Any]:
    data = ProductivityService(ctx.db, ctx.user).summary(a.days)
    return {k: v for k, v in data.items() if k not in ("trend", "hours")}


def _do_work(ctx: Context, a: DoWorkArgs) -> dict[str, Any]:
    text = TaskDoer(ctx.db, ctx.user, ctx.sarvam).run(a.request, a.task_id, ctx.last_work, commit=False)
    ctx.last_work = text
    return {"text": text, "task_id": str(a.task_id) if a.task_id else None}


def _free_time(ctx: Context, a: FreeTimeArgs) -> dict[str, Any]:
    day = a.day or local_day(ctx.user)
    gaps = ctx.planner().free_time(day, a.minutes)
    note = "" if ctx.calendar is not None else "The calendar is not connected, so meetings there are not included."
    free = [{"from": start.isoformat(), "to": end.isoformat()} for start, end in gaps]
    return {"day": day.isoformat(), "free": free, "note": note}


def _work_feedback(result: dict[str, Any]) -> dict[str, Any]:
    """The user sees the text itself. Given the whole text, the model repeats it in its reply."""
    blanks = _blanks(result["text"])
    return {"status": "done", "note": "The full text is on screen. Do not repeat it.", "user_must_fill_in": blanks}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[Context, Any], Any]  # auto: returns a result. approval: returns a Proposal.
    execute: Callable[[Context, Any], dict[str, Any]] | None = None
    execute_args: type[BaseModel] | None = None
    destructive: bool = False
    feedback: Callable[[dict[str, Any]], dict[str, Any]] | None = None  # what the model sees, if not the result

    @property
    def on_device(self) -> bool:
        return self.execute in (_on_device, _run_email, _run_meeting)

    @property
    def needs_approval(self) -> bool:
        return self.execute is not None

    def spec(self) -> dict[str, Any]:
        schema = self.args.model_json_schema()
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": schema},
        }


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool("plan_goals", "Break new goals into tasks and schedule them. Needs approval.",
             PlanGoalsArgs, _propose_goals, _run_goals, PlanDrafts),
        Tool("create_task", "Add one simple task. Needs approval.",
             TaskCreate, _propose_create, _run_create, TaskCreate),
        Tool("update_task", "Change fields of a task. Send only what changes. Needs approval.",
             UpdateTaskArgs, _propose_update, _run_update, UpdateTaskArgs),
        Tool("delete_task", "Permanently delete a task. Needs approval.",
             TaskRef, _propose_delete, _run_delete, TaskRef, destructive=True),
        Tool("list_tasks", "Look up the user's tasks.", ListTasksArgs, _list),
        Tool("prioritize_tasks", "Open tasks in the order they should be done.", NoArgs, _prioritize),
        Tool("generate_daily_plan", "Schedule existing tasks around current commitments. Needs approval.",
             DailyPlanArgs, _propose_day, _run_plan, PlanRef),
        Tool("reschedule_task", "Move one task to a new start time. Needs approval.",
             RescheduleArgs, _propose_reschedule, _run_plan, PlanRef),
        Tool("start_focus_session", "Start the focus timer now, optionally on a task.", FocusStart, _focus),
        Tool("complete_task", "Mark a task as done, only when the user says it is.", TaskRef, _complete),
        Tool("do_work", "Do the work itself: write or revise an email, message, notes, questions, summary, checklist.",
             DoWorkArgs, _do_work, feedback=_work_feedback),
        Tool("send_text", "Text someone (SMS). They see the message and tap Send.",
             SendTextArgs, _propose_text, _on_device, SendTextArgs),
        Tool("send_email", "Email someone. They see the email and tap the button to send it.",
             SendEmailArgs, _propose_email, _run_email, SendEmailArgs),
        Tool("find_free_time", "Free times in their work hours on a day, around meetings and planned work.",
             FreeTimeArgs, _free_time),
        Tool("plan_meeting", "Put a meeting in their calendar, with an agenda. Needs approval.",
             MeetingArgs, _propose_meeting, _run_meeting, MeetingArgs),
        Tool("get_productivity_summary", "Completed tasks, focus time and streak.", SummaryArgs, _summary),
    ]
}
