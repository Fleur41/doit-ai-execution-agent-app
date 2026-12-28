"""Everything the model can do. Each tool validates its arguments and acts only for the signed-in user.

`auto` tools run at once: they read, or do something small the user asked for and can undo.
`approval` tools only build a preview; `execute` runs later, when the user approves.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import cached_property
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.clock import local_day, utcnow
from app.core.errors import AppError
from app.models import DailyPlan, Recording, User
from app.models.enums import OPEN_STATUSES, RecordingStatus, TaskSource, TaskStatus
from app.repositories.base import get_owned
from app.schemas.agent import ApproveIn, CalendarEvent
from app.schemas.commitments import Owed
from app.schemas.common import AwareDatetime, StrictInput, Title
from app.schemas.focus import FocusStart
from app.schemas.planner import BlockOut, Busy, BusyTime, PlanOut, TaskDraft
from app.schemas.tasks import TaskCreate, TaskOut, TaskUpdate
from app.services.ai.doer import TaskDoer, blanks
from app.services.ai.goal_planner import GoalPlanner, tidy
from app.services.commitments.service import CommitmentService
from app.services.documents.reader import passages
from app.services.focus.service import FocusService
from app.services.google.client import GoogleService, is_email
from app.services.planner.engine import Schedule
from app.services.planner.service import PlannerService
from app.services.productivity.service import ProductivityService
from app.services.projects.service import ProjectService
from app.services.research.service import research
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
    document: str = ""  # the text of the file that this conversation is about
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
    available_minutes: int | None = Field(
        None, ge=10, le=960, description="Only if they said how long they have. With several days: per day"
    )
    days: int = Field(1, ge=1, le=7, description="How many days to spread it over: 3 for 'the next 3 days'")
    first_day: date | None = Field(None, description="Only if they named the day to start")
    project: str = Field(
        "", max_length=80,
        description="Name of the project all of it belongs to: one from `projects`, or a new one if they ask for it",
    )


class PlanDrafts(StrictInput):
    tasks: list[TaskDraft] = Field(min_length=1, max_length=12)
    available_minutes: int = Field(ge=10, le=960)
    days: int = Field(1, ge=1, le=7)
    first_day: date | None = None
    busy: Busy = []
    project: str = Field("", max_length=80)  # its name; created on approval if there is none yet


class PlanDaysArgs(StrictInput):
    days: int = Field(ge=2, le=7)
    first_day: date | None = Field(None, description="Only if they named the day to start")
    available_minutes: int | None = Field(None, ge=10, le=960, description="Per day, only if they said so")
    task_ids: list[uuid.UUID] | None = Field(None, max_length=50, description="Omit to plan every open task")


class DaysPlan(PlanDaysArgs):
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
    may_ask: bool = Field(True, description="False once they answered your questions or told you to just write it")


class ResearchArgs(StrictInput):
    topic: str = Field(min_length=3, max_length=1000, description="What they want to know, as a full question")
    searches: list[Title] = Field(
        min_length=1, max_length=3,
        description="One to three short searches, two to five words each, such as names and key terms. In English",
    )


class DocumentArgs(StrictInput):
    words: str = Field(min_length=2, max_length=300, description="Words to look for, in the language of the document")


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


class EventRef(StrictInput):
    event_id: str = Field(min_length=1, max_length=1024, description="`id` of the meeting in `calendar`")


class MoveMeetingArgs(EventRef):
    starts_at: AwareDatetime | None = Field(None, description="New start, ISO 8601 with offset. Omit to keep it")
    minutes: int | None = Field(None, ge=5, le=720, description="New length. Omit to keep it")


class MovedMeeting(EventRef):
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class OpenAppArgs(StrictInput):
    app: str = Field(min_length=1, max_length=60, description="The app's name, such as WhatsApp or YouTube")


class SendInAppArgs(StrictInput):
    app: str = Field(min_length=1, max_length=60, description="WhatsApp, Telegram, Slack…")
    to: str = Field("", max_length=100, description="Phone number, name as saved in their contacts, or group name")
    group: bool = Field(False, description="`to` is a group")
    message: str = Field("", max_length=8000, description="The whole message. Omit to send the full minutes")
    recording_id: uuid.UUID | None = Field(None, description="Send the minutes of this recording")


class RecordArgs(StrictInput):
    title: str = Field("", max_length=200, description="What the meeting is about, if they said")


class RecordingRef(StrictInput):
    recording_id: uuid.UUID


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
    return {k: data[k] for k in keys} | {k: data[k] for k in ("repeat", "remind_at") if data[k]}


def merged(schedules: list[Schedule]) -> Schedule:
    return Schedule(
        [b for s in schedules for b in s.blocks], [u for s in schedules for u in s.unscheduled],
        [w for s in schedules for w in s.warnings],
    )


def schedule_drafts(planner: PlannerService, args: PlanDrafts) -> Schedule:
    if args.days == 1:
        return planner.preview(args.tasks, args.available_minutes)
    windows = planner.windows(args.days, args.available_minutes, args.first_day)
    return merged(planner.preview_days(planner.draft_items(args.tasks), windows))


def blocks_out(schedule: Schedule) -> list[dict[str, Any]]:
    return [
        BlockOut(kind=b.kind, title=b.title, starts_at=b.starts_at, ends_at=b.ends_at).model_dump(mode="json")
        | {"ref": b.key}
        for b in schedule.blocks
    ]


def drafts_preview(args: PlanDrafts, schedule: Schedule) -> dict[str, Any]:
    tasks = [t.model_dump(mode="json") for t in args.tasks]
    return {
        "type": "drafts", "tasks": tasks, "available_minutes": args.available_minutes, "days": args.days,
        "project": args.project, "blocks": blocks_out(schedule),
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


def propose_drafts(
    ctx: Context, drafts: list[TaskDraft], available: int | None, days: int = 1, first: date | None = None,
    project: str = "",
) -> Proposal:
    planner = ctx.planner()
    if days > 1:
        args = PlanDrafts(
            tasks=drafts, available_minutes=available or _work_day(ctx.user), days=days, first_day=first,
            busy=ctx.busy(), project=project,
        )
        schedule = schedule_drafts(planner, args)
        return Proposal(_drafts_summary(args), args.model_dump(mode="json"), drafts_preview(args, schedule))
    if available is None:  # no limit given: allow for the work plus breaks
        available = min(960, max(30, int(sum(d.estimated_minutes for d in drafts) * 1.4)))
    args = PlanDrafts(tasks=drafts, available_minutes=available, busy=ctx.busy(), project=project)
    args, schedule = shorten_to_fit(planner, args, planner.preview(args.tasks, available))
    return Proposal(_drafts_summary(args), args.model_dump(mode="json"), drafts_preview(args, schedule))


def _drafts_summary(args: PlanDrafts) -> str:
    count = len(args.tasks)
    where = "add them to today's plan" if args.days == 1 else f"spread them over {args.days} days"
    return f"Create {count} task{'s' if count != 1 else ''} and {where}"


def _work_day(user: User) -> int:
    start, end = user.preferences.work_start, user.preferences.work_end
    return max(60, min(960, (end.hour - start.hour) * 60 + end.minute - start.minute))


def _plan_proposal(plan: DailyPlan, summary: str) -> Proposal:
    return Proposal(summary, {"plan_id": str(plan.id)}, {"type": "plan", "plan": dump(PlanOut, plan)})


# --- approval tools: propose, then execute ---------------------------------------------------------------------


def _propose_goals(ctx: Context, a: PlanGoalsArgs) -> Proposal:
    drafts = GoalPlanner(ctx.sarvam).decompose(ctx.user, a.request, a.available_minutes, a.days)
    return propose_drafts(ctx, drafts, a.available_minutes, a.days, a.first_day, a.project)


def _run_goals(ctx: Context, a: PlanDrafts) -> dict[str, Any]:
    planner = PlannerService(ctx.db, ctx.user, a.busy)
    project = ProjectService(ctx.db, ctx.user).named(a.project).id if a.project else None
    tasks, plans = planner.create_from_drafts(tidy(a.tasks), a.available_minutes, a.days, a.first_day, project)
    return {"tasks": [brief(t) for t in tasks], "plan": dump(PlanOut, plans[0])}


def _propose_days(ctx: Context, a: PlanDaysArgs) -> Proposal:
    planner = ctx.planner()
    windows = planner.windows(a.days, a.available_minutes, a.first_day)
    items = planner.open_items(a.task_ids, local_day(ctx.user, windows[-1][0]))
    if not items:
        raise AppError("They have no open tasks. Ask what they want to get done in those days.")
    schedule = merged(planner.preview_days(items, windows))
    if not schedule.blocks:
        raise AppError("Nothing fits in those days. Suggest longer days or shorter tasks.")
    args = DaysPlan(
        days=a.days, first_day=local_day(ctx.user, windows[0][0]), available_minutes=a.available_minutes,
        task_ids=[uuid.UUID(i.key) for i in items][:50], busy=ctx.busy(),
    )
    count = len({b.key for b in schedule.blocks if b.key})
    return Proposal(
        f"Spread {count} task{'s' if count != 1 else ''} over {a.days} days", args.model_dump(mode="json"),
        {"type": "days", "blocks": blocks_out(schedule), "warnings": schedule.warnings},
    )


def _run_days(ctx: Context, a: DaysPlan) -> dict[str, Any]:
    planner = PlannerService(ctx.db, ctx.user, a.busy)
    windows = planner.windows(a.days, a.available_minutes, a.first_day)
    return {"plan": dump(PlanOut, planner.use_days(a.task_ids or [], windows, "Planned with DOIT.")[0])}


def _project_name(ctx: Context, project_id: uuid.UUID | None) -> str:
    return ProjectService(ctx.db, ctx.user).get(project_id).name if project_id else ""


def _check_reminder(at: datetime | None) -> None:
    if at and at <= utcnow():
        raise AppError("The time of that reminder has passed. Ask when to remind them.")


def _propose_create(ctx: Context, a: TaskCreate) -> Proposal:
    _check_reminder(a.remind_at)
    if a.repeat:
        a.repeat, a.deadline = TaskService(ctx.db, ctx.user).settled(a.repeat, a.deadline or a.remind_at)
    data, project = a.model_dump(mode="json"), _project_name(ctx, a.project_id)
    return Proposal(f"Create “{a.title}”", data, {"type": "task", "task": data, "project": project})


def _run_create(ctx: Context, a: TaskCreate) -> dict[str, Any]:
    return {"tasks": [brief(TaskService(ctx.db, ctx.user).create(a, source=TaskSource.ai, commit=False))]}


def _propose_update(ctx: Context, a: UpdateTaskArgs) -> Proposal:
    _check_reminder(a.remind_at)
    service = TaskService(ctx.db, ctx.user)
    task = service.get(a.task_id)
    if a.repeat:  # the card shows when it comes first
        a.repeat, first = service.settled(a.repeat, a.deadline or task.deadline)
        if first != task.deadline:
            a.deadline = first
    changes = a.model_dump(mode="json", exclude_unset=True, exclude={"task_id"})
    before = {k: v for k, v in dump(TaskOut, task).items() if k in changes}
    after = dict(changes)
    if "project_id" in changes:  # people know their projects by name
        del before["project_id"], after["project_id"]
        before["project"] = _project_name(ctx, task.project_id) or None
        after["project"] = _project_name(ctx, a.project_id) or None
    return Proposal(
        f"Update “{task.title}”", {"task_id": str(a.task_id), **changes},
        {"type": "changes", "title": task.title, "before": before, "after": after},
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


def _propose_text(ctx: Context, a: SendTextArgs) -> Proposal:
    if missing := blanks(a.message):
        raise AppError(f"Ask the user for {', '.join(missing)} first. A text cannot contain blanks.")
    return Proposal(f"Text to {a.to}", a.model_dump(), {"type": "text", "to": a.to, "message": a.message})


def _propose_open(ctx: Context, a: OpenAppArgs) -> Proposal:
    return Proposal(f"Open {a.app}", a.model_dump(), {"type": "open_app", "app": a.app})


class SentInAppArgs(SendInAppArgs):
    """As stored: `promises` is what the message is about. The model never sees or fills in this field."""

    promises: list[Owed] = Field([], max_length=20)


def _sent_in_app(ctx: Context, a: SentInAppArgs) -> dict[str, Any]:
    CommitmentService(ctx.db, ctx.user).track(a.to, a.promises)
    return _on_device(ctx, a)


def _propose_in_app(ctx: Context, a: SendInAppArgs) -> Proposal:
    message = a.message
    if not message and a.recording_id:
        message = _minutes(ctx, a.recording_id).minutes[:8000]
    if not message:
        raise AppError("Pass the message, or the recording whose minutes to send.")
    if missing := blanks(message):
        raise AppError(f"Ask the user for {', '.join(missing)} first. A message cannot contain blanks.")
    data = a.model_copy(update={"message": message}).model_dump(mode="json")
    preview = {"type": "app_message", **{k: data[k] for k in ("app", "to", "group", "message")}}
    return Proposal(f"{a.app} message to {a.to}" if a.to else f"{a.app} message", data, preview)


def _propose_record(ctx: Context, a: RecordArgs) -> Proposal:
    summary = f"Record: {a.title}" if a.title else "Record this meeting"
    return Proposal(summary, a.model_dump(), {"type": "record", "title": a.title})


def _propose_email(ctx: Context, a: SendEmailArgs) -> Proposal:
    subject, body = a.subject, a.body or ctx.last_work
    if not body:
        raise AppError("There is no text yet. Pass the body.")
    if body.startswith("Subject:"):
        first, _, body = body.partition("\n")
        subject = subject or first.removeprefix("Subject:").strip()
    args = SendEmailArgs(to=a.to, subject=subject[:200], body=body.strip()[:8000])
    missing = blanks(f"{subject} {body}")
    # With blanks left, it opens in their email app, where they can fill them in.
    google = ctx.google.can_send and not missing
    preview = {"type": "email", **args.model_dump(), "blanks": missing, "google": google}
    return Proposal(f"Email to {a.to}" if a.to else "Email", args.model_dump(), preview)


def _conflicts(ctx: Context, starts_at: datetime, ends_at: datetime, without: str = "") -> list[str]:
    events = [e for e in ctx.calendar or [] if not e.all_day and not (without and e.id == without)]
    taken = [(e.title, e.starts_at, e.ends_at) for e in events]
    if plan := ctx.planner().active(local_day(ctx.user, starts_at)):
        planned = [b for b in plan.blocks if b.kind == "task" and b.status == "scheduled"]
        taken += [(b.title, b.starts_at, b.ends_at) for b in planned]
    return list(dict.fromkeys(t for t, start, end in taken if start < ends_at and end > starts_at))


def _event(ctx: Context, event_id: str) -> CalendarEvent:
    event = next((e for e in ctx.calendar or [] if e.id == event_id), None)
    if event is None or not ctx.google.can_schedule:
        raise AppError(
            "DOIT can only change meetings that have an `id` in `calendar`: those of the next two weeks in a connected "
            "Google Calendar. Tell them to change this one in their calendar app, or to connect Google in Settings."
        )
    return event


def _propose_move(ctx: Context, a: MoveMeetingArgs) -> Proposal:
    event = _event(ctx, a.event_id)
    if not event.mine:
        raise AppError("Only the person who planned that meeting can move it. Offer to write to them.")
    if event.all_day:
        raise AppError("That lasts all day, so it has no time to move. They can change it in their calendar.")
    starts_at = a.starts_at or event.starts_at
    ends_at = starts_at + (timedelta(minutes=a.minutes) if a.minutes else event.ends_at - event.starts_at)
    if starts_at < utcnow():
        raise AppError("That time has passed. Suggest a later one.")
    if (starts_at, ends_at) == (event.starts_at, event.ends_at):
        raise AppError("The meeting is already at that time. Ask what should change.")
    args = MovedMeeting(event_id=event.id, starts_at=starts_at, ends_at=ends_at).model_dump(mode="json")
    before = event.model_dump(mode="json")
    return Proposal(f"Move “{event.title}”", args, {
        "type": "meeting_move", "title": event.title, "starts_at": args["starts_at"], "ends_at": args["ends_at"],
        "before": {k: before[k] for k in ("starts_at", "ends_at")}, "guests": event.guests,
        "conflicts": _conflicts(ctx, starts_at, ends_at, event.id),
    })


def _run_move(ctx: Context, a: MovedMeeting) -> dict[str, Any]:
    return {"google": True, "link": ctx.google.move_meeting(a.event_id, a.starts_at, a.ends_at)}


def _propose_cancel(ctx: Context, a: EventRef) -> Proposal:
    event = _event(ctx, a.event_id)
    shown = event.model_dump(mode="json", include={"title", "starts_at", "ends_at", "all_day", "mine", "guests"})
    summary = f"Cancel “{event.title}”" if event.mine else f"Remove “{event.title}” from your calendar"
    return Proposal(summary, a.model_dump(), {"type": "meeting_cancel", **shown})


def _run_cancel(ctx: Context, a: EventRef) -> dict[str, Any]:
    ctx.google.cancel_meeting(a.event_id)
    return {"google": True}


def _propose_meeting(ctx: Context, a: MeetingArgs) -> Proposal:
    if a.starts_at < utcnow():
        raise AppError("That time has passed. Suggest a later one.")
    ends_at = a.starts_at + timedelta(minutes=a.minutes)
    conflicts = _conflicts(ctx, a.starts_at, ends_at)
    data = a.model_dump(mode="json")
    end = CalendarEvent(starts_at=a.starts_at, ends_at=ends_at).model_dump(mode="json")["ends_at"]
    preview = {"type": "meeting", **data, "ends_at": end, "conflicts": conflicts, "google": ctx.google.can_schedule}
    return Proposal(f"Meeting: {a.title}", data, preview | {"guests": [p for p in a.people if is_email(p)]})


def _on_device(ctx: Context, a: BaseModel) -> dict[str, Any]:
    return {"on_device": True}


def _run_email(ctx: Context, a: SendEmailArgs) -> dict[str, Any]:
    if not ctx.approval.google:
        return {"on_device": True}
    if missing := blanks(f"{a.subject} {a.body}"):
        raise AppError(f"Fill in {', '.join(missing)} first.")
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


def _minutes(ctx: Context, recording_id: uuid.UUID) -> Recording:
    recording = get_owned(ctx.db, Recording, ctx.user.id, recording_id)
    if recording.status != RecordingStatus.ready:
        raise AppError(recording.error or "The minutes are still being written. They take a few minutes.")
    return recording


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
    doer = TaskDoer(ctx.db, ctx.user, ctx.sarvam)
    work = doer.run(a.request, a.task_id, ctx.last_work, may_ask=a.may_ask, commit=False)
    if work.questions:
        return {"questions": work.questions}
    ctx.last_work = work.text
    return {"text": work.text, "task_id": str(a.task_id) if a.task_id else None}


def _research(ctx: Context, a: ResearchArgs) -> dict[str, Any]:
    ctx.db.commit()  # never hold a transaction open while waiting for a website or the model
    found = research(ctx.sarvam, ctx.user, a.topic, a.searches)
    ctx.last_work = found["text"]
    return found


def _read_document(ctx: Context, a: DocumentArgs) -> dict[str, Any]:
    if not ctx.document:
        raise AppError("There is no document in this conversation. They can add one next to the message box.")
    found = passages(ctx.document, a.words)
    if not found:
        return {"passages": "", "note": "Those words are not in it. Try others, or say so."}
    return {"passages": found}


def _free_time(ctx: Context, a: FreeTimeArgs) -> dict[str, Any]:
    day = a.day or local_day(ctx.user)
    gaps = ctx.planner().free_time(day, a.minutes)
    note = "" if ctx.calendar is not None else "The calendar is not connected, so meetings there are not included."
    free = [{"from": start.isoformat(), "to": end.isoformat()} for start, end in gaps]
    return {"day": day.isoformat(), "free": free, "note": note}


def _read_minutes(ctx: Context, a: RecordingRef) -> dict[str, Any]:
    recording = _minutes(ctx, a.recording_id)
    return {"title": recording.title, "started_at": recording.started_at.isoformat(), "minutes": recording.minutes}


def _work_feedback(result: dict[str, Any]) -> dict[str, Any]:
    """The user sees the text itself. Given the whole text, the model repeats it in its reply."""
    if result.get("questions"):
        return {"status": "needs_details", "note": "Nothing is written yet. Ask the user this.", **result}
    missing = blanks(result["text"])
    return {"status": "done", "note": "The full text is on screen. Do not repeat it.", "user_must_fill_in": missing}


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
        return self.execute in (_on_device, _sent_in_app, _run_email, _run_meeting)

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
        Tool("plan_days", "Spread existing tasks over the next 2 to 7 days. Needs approval.",
             PlanDaysArgs, _propose_days, _run_days, DaysPlan),
        Tool("reschedule_task", "Move one task to a new start time. Needs approval.",
             RescheduleArgs, _propose_reschedule, _run_plan, PlanRef),
        Tool("start_focus_session", "Start the focus timer now, optionally on a task.", FocusStart, _focus),
        Tool("complete_task", "Mark a task as done, only when the user says it is.", TaskRef, _complete),
        Tool("do_work", "Do the work itself: write or revise an email, message, notes, questions, summary, checklist.",
             DoWorkArgs, _do_work, feedback=_work_feedback),
        Tool("research", "Look something up on the internet and write a short report with its sources.",
             ResearchArgs, _research, feedback=_work_feedback),
        Tool("read_document", "Find the passages about something in the document of this conversation.",
             DocumentArgs, _read_document),
        Tool("send_text", "Text someone (SMS). They see the message and tap Send.",
             SendTextArgs, _propose_text, _on_device, SendTextArgs),
        Tool("send_email", "Email someone. They see the email and tap the button to send it.",
             SendEmailArgs, _propose_email, _run_email, SendEmailArgs),
        Tool("open_app", "Open an app on their phone.", OpenAppArgs, _propose_open, _on_device, OpenAppArgs),
        Tool("send_in_app", "Message a person or group in WhatsApp or another app. They tap Send there.",
             SendInAppArgs, _propose_in_app, _sent_in_app, SentInAppArgs),
        Tool("record_meeting", "Record the meeting they are in and write the minutes. They tap Start.",
             RecordArgs, _propose_record, _on_device, RecordArgs),
        Tool("read_minutes", "The minutes of a meeting they recorded.", RecordingRef, _read_minutes),
        Tool("find_free_time", "Free times in their work hours on a day, around meetings and planned work.",
             FreeTimeArgs, _free_time),
        Tool("plan_meeting", "Put a meeting in their calendar, with an agenda. Needs approval.",
             MeetingArgs, _propose_meeting, _run_meeting, MeetingArgs),
        Tool("move_meeting", "Give a meeting in their calendar another time or length. Needs approval.",
             MoveMeetingArgs, _propose_move, _run_move, MovedMeeting),
        Tool("cancel_meeting", "Cancel a meeting in their calendar. Needs approval.",
             EventRef, _propose_cancel, _run_cancel, EventRef, destructive=True),
        Tool("get_productivity_summary", "Completed tasks, focus time and streak.", SummaryArgs, _summary),
    ]
}
