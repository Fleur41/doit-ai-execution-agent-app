"""The tool-calling loop, and the approval gate in front of everything that changes data."""

import json
import logging
import re
import time
import uuid
from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.prompts import AGENT_PROMPT, NUDGE_PROMPT
from app.agents.tools import (
    TOOLS,
    Context,
    PlanDrafts,
    PlanRef,
    Proposal,
    SendInAppArgs,
    SentInAppArgs,
    brief,
    drafts_preview,
    propose_drafts,
    schedule_drafts,
)
from app.core.clock import localize, utcnow, zone
from app.core.config import get_settings
from app.core.errors import AppError, Conflict
from app.models import AgentExecution, Commitment, Conversation, DailyPlan, Message, Recording, Task, User
from app.models.enums import OPEN_STATUSES, ExecutionStatus, MessageRole, PlanStatus
from app.repositories.base import get_owned
from app.repositories.tasks import TaskRepository
from app.schemas.agent import ApproveIn, DecideIn, DraftEdit, ExecutionOut, MessageEdit, MessageIn
from app.schemas.common import Link
from app.schemas.planner import TaskDraft
from app.services.ai.basic_planner import basic_drafts, parse_minutes
from app.services.ai.document import sum_up
from app.services.ai.goal_planner import tidy
from app.services.ai.links import save_page
from app.services.ai.photo import InPhoto, read_photo
from app.services.ai.promises import Promises, by_words, days_needed, find_promises, write_message
from app.services.commitments.service import CommitmentService
from app.services.documents.reader import read_document
from app.services.google.client import merge
from app.services.planner.service import PlannerService
from app.services.projects.service import ProjectService
from app.services.recordings.service import default_title
from app.services.sarvam.client import AIUnavailable, ChatResult, SarvamService, ToolCall

log = logging.getLogger("doit.agent")


def _only_a_link(text: str) -> str | None:
    """A message that is nothing but a web address means "save this page"."""
    text = text.strip()
    if not re.fullmatch(r"(https?://|www\.)\S+", text, re.I):
        return None
    try:
        return TypeAdapter(Link).validate_python(text if "://" in text else f"https://{text}")
    except ValidationError:
        return None


def _redated(before: list[TaskDraft], after: list[TaskDraft]) -> list[TaskDraft]:
    """A deadline that the user chose no longer comes from what was said."""
    known = {t.ref: t.deadline for t in before}
    chosen = [t for t in after if t.deadline != known.get(t.ref)]
    for t in chosen:
        _not_passed(t.title, t.deadline)
    return [t.model_copy(update={"due_words": ""}) if t in chosen else t for t in after]


def _not_passed(title: str, deadline: datetime | None) -> None:
    if deadline and deadline <= utcnow():
        message = f"The deadline of “{title}” has already passed. Choose a later one."
        raise AppError(message, code="deadline_passed")


class ExecutionAgent:
    def __init__(self, db: Session, user: User, sarvam: SarvamService):
        self.db, self.user, self.sarvam = db, user, sarvam
        self.ctx = Context(db, user, sarvam)
        self.settings = get_settings()

    # --- conversation ---------------------------------------------------------------------------------------

    def handle(self, data: MessageIn) -> Message:
        if url := _only_a_link(data.content):
            return self.from_link(url, data.client_id)
        self.ctx.calendar = merge(data.calendar, self.ctx.google.events())
        if data.conversation_id:
            conversation = get_owned(self.db, Conversation, self.user.id, data.conversation_id)
        else:
            conversation = Conversation(user_id=self.user.id, title=data.content[:80])
            self.db.add(conversation)
            self.db.flush()
        question = Message(
            user_id=self.user.id, conversation_id=conversation.id, client_id=data.client_id,
            role=MessageRole.user, content=data.content, created_at=utcnow(),
        )
        self.db.add(question)
        conversation.updated_at = utcnow()
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return self._earlier_reply(data.client_id)

        # The reply row exists before any tool runs, so every execution can point at it.
        reply = Message(
            user_id=self.user.id, conversation_id=conversation.id, role=MessageRole.assistant, content="",
            created_at=utcnow(),
        )
        self.db.add(reply)
        self.db.commit()
        try:
            reply.content = self._converse(conversation.id, question, reply.id)
            reply.engine = self.settings.sarvam_chat_model
        except AIUnavailable as exc:
            self.db.rollback()
            reply.content = self._fallback(data.content, reply.id, exc)
            reply.engine = "basic"
        except Exception:
            self.db.rollback()
            reply.content = "Something went wrong while I was working on that. Please try again."
            reply.engine = "error"
            log.exception("agent run failed")
        self.db.commit()
        self.db.refresh(reply)
        return reply

    def follow_up(self, recording: Recording) -> Message:
        """After a meeting: the user's own promises become a plan, everyone else's a message to them. All of it waits
        for approval, like any other suggestion."""
        self.db.commit()  # never hold a transaction open while waiting for the model
        found = find_promises(self.sarvam, self.user, recording)
        proposals = []
        if found.mine:
            self.ctx.calendar = self.ctx.google.events()
            days = days_needed(found.mine, self.user)
            project = self._project_for(recording, found.mine)
            proposals.append(("plan_goals", propose_drafts(self.ctx, found.mine, None, days, project=project)))
        for o in found.others:
            message = self._in_whatsapp(o.person, o.message)
            promised = message.arguments["promises"] = [p.model_dump(mode="json") for p in o.promises]
            message.preview["dates"] = [
                {"what": p["what"], "deadline": p["due_at"], "due_words": words, "by": by}
                for p, words, by in zip(promised, o.due_words, o.by, strict=True)
            ]
            message.preview["editable"] = True
            proposals.append(("send_in_app", message))
        return self._start_conversation(f"Get “{recording.title}” done", self._promised(found), proposals)

    def from_photo(self, photo: bytes, client_id: uuid.UUID) -> Message:
        """The tasks on a list or a whiteboard become a plan, which waits for approval. The photo itself is not kept."""
        if self._sent(client_id):
            return self._earlier_reply(client_id)
        self.db.commit()  # never hold a transaction open while waiting for the model
        found = read_photo(self.sarvam, self.user, photo)
        self.ctx.calendar = self.ctx.google.events()
        project = found.goal if len(found.tasks) > 1 else ""
        plan = propose_drafts(self.ctx, found.tasks, None, days_needed(found.tasks, self.user), project=project)
        return self._start_conversation(
            f"Photo: {found.goal}" if found.goal else "Tasks from a photo", self._seen(found), [("plan_goals", plan)],
            client_id, self.settings.sarvam_vision_model,
        )

    def from_document(self, data: bytes, name: str, client_id: uuid.UUID) -> Message:
        """Sums up a document and suggests what to do because of it. Its text stays with the conversation, for
        questions about it. The file itself is not kept."""
        if self._sent(client_id):
            return self._earlier_reply(client_id)
        self.db.commit()  # never hold a transaction open while waiting for the model
        name = " ".join(name.replace("\0", "").split())[:200] or "Document"
        text = read_document(data)
        found = sum_up(self.sarvam, self.user, name, text)
        reply, proposals = f"{found.title}\n\n{found.text}", []
        if not found.whole:
            reply += "\n\nIt is long, so this covers its first part. You can ask me about the rest."
        if n := len(found.tasks):
            reply += f"\n\nIt asks you to do {n} thing{'s' if n != 1 else ''}. Nothing is saved until you approve it."
            self.ctx.calendar = self.ctx.google.events()
            days = days_needed(found.tasks, self.user)
            project = found.title if n > 1 else ""
            proposals.append(("plan_goals", propose_drafts(self.ctx, found.tasks, None, days, project=project)))
        return self._start_conversation(found.title, reply, proposals, client_id, question=name, document=(name, text))

    def from_link(self, url: str, client_id: uuid.UUID, title: str = "") -> Message:
        """A saved web page becomes one task, to read it or to do what it is about. It waits for approval."""
        if self._sent(client_id):
            return self._earlier_reply(client_id)
        self.db.commit()  # never hold a transaction open while waiting for a website or the model
        page = save_page(self.sarvam, self.user, url, title)
        task = page.task
        text = task.description if page.opened else "I could not open that page, so I only know its address."
        mine = select(Task.title).where(
            Task.user_id == self.user.id, Task.link == task.link, Task.status.in_(OPEN_STATUSES)
        )
        if already := self.db.scalar(mine.limit(1)):
            text += f" You already saved it, as “{already}”."
        text = f"{text} Shall I add this to your tasks?".strip()
        proposal: Proposal = TOOLS["create_task"].run(self.ctx, task)  # type: ignore[assignment]
        return self._start_conversation(
            task.title, text, [("create_task", proposal)], client_id, None if page.by_ai else "basic", url,
        )

    def _sent(self, client_id: uuid.UUID) -> bool:
        mine = select(Message.id).where(Message.user_id == self.user.id, Message.client_id == client_id)
        return self.db.scalar(mine) is not None

    @staticmethod
    def _seen(found: InPhoto) -> str:
        n = len(found.tasks)
        text = f"I found {n} thing{'s' if n != 1 else ''} to do in your photo. Check that I read it right, and change "
        text += "what is wrong. Nothing is saved until you approve it."
        if found.done:
            text += f" I left out {found.done} that {'is' if found.done == 1 else 'are'} already ticked off."
        if found.left_out:
            text += f" These did not fit, so ask me to plan them next: {'; '.join(found.left_out)}."
        return text

    def _project_for(self, recording: Recording, tasks: Sequence[TaskDraft]) -> str:
        """Several promises from one meeting usually lead to the same goal. The user can change it on the card."""
        title = recording.title
        unnamed = title == default_title(recording.started_at, self.user) or re.search(r"\d{6}", title)
        return "" if len(tasks) < 2 or unnamed else title[:80].strip()

    def nudge(self, c: Commitment) -> Message:
        """A friendly reminder to someone who promised the user something."""
        tz = zone(self.user)
        due = f"{c.due_at.astimezone(tz):%A %H:%M}" if c.due_at else None
        about = {
            "from": self.user.full_name, "to": c.person, "promise": c.what, "their_words": c.quote,
            "meeting": c.meeting, "due": due, "overdue": bool(c.due_at and c.due_at < utcnow()),
        }
        prompt = NUDGE_PROMPT.format(language=self.user.preferences.language)
        self.db.commit()  # never hold a transaction open while waiting for the model
        plain = f"Hi {c.person}, a friendly reminder about this: {c.what}. How is it going?"
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
        ]
        try:
            proposal = self._in_whatsapp(c.person, self.sarvam.chat(messages, max_tokens=600, reason=False).text)
        except AppError as exc:  # Sarvam is down, or left a blank in the message
            log.warning("plain nudge used: %s", exc.message)
            proposal = self._in_whatsapp(c.person, plain)
        text = f"Here is a reminder for {c.person}. Nothing is sent until you tap Send in WhatsApp."
        return self._start_conversation(f"Remind {c.person}", text, [("send_in_app", proposal)])

    def _in_whatsapp(self, person: str, message: str) -> Proposal:
        args = SendInAppArgs(app="WhatsApp", to=person, message=message)
        return TOOLS["send_in_app"].run(self.ctx, args)  # type: ignore[return-value]

    def _start_conversation(
        self, title: str, text: str, proposals: Sequence[tuple[str, Proposal]], client_id: uuid.UUID | None = None,
        engine: str | None = None, question: str | None = None, document: tuple[str, str] | None = None,
    ) -> Message:
        """Suggestions that started with a button, a photo or a link rather than with a request."""
        conversation = Conversation(user_id=self.user.id, title=title[:80], updated_at=utcnow())
        if document:
            conversation.document_name, conversation.document = document
        self.db.add(conversation)
        self.db.flush()
        common = {"user_id": self.user.id, "conversation_id": conversation.id}
        asked = Message(
            **common, client_id=client_id or uuid.uuid4(), role=MessageRole.user, content=question or title,
            created_at=utcnow(),
        )
        reply = Message(
            **common, role=MessageRole.assistant, content=text, engine=engine or self.settings.sarvam_chat_model,
            created_at=utcnow() + timedelta(milliseconds=1),
        )
        self.db.add_all([asked, reply])
        try:
            self.db.flush()
        except IntegrityError:  # the same photo or link arrived twice at once
            self.db.rollback()
            if client_id is None:
                raise
            return self._earlier_reply(client_id)
        for n, (tool, proposal) in enumerate(proposals):
            at = utcnow() + timedelta(milliseconds=n)  # keeps the cards in this order
            execution = AgentExecution(user_id=self.user.id, message_id=reply.id, tool=tool, created_at=at)
            self._fill(execution, proposal)
            self.db.add(execution)
        self.db.commit()
        self.db.refresh(reply)
        return reply

    @staticmethod
    def _promised(found: Promises) -> str:
        nameless = ""
        if found.nameless:
            nameless = f" Someone whose name was never said also promised this: {'; '.join(found.nameless)}."
            nameless += " Name them under “Show what was said” in the meeting, then tap Get it done again."
        if not found.mine and not found.others:
            return nameless.strip() or "Nobody promised anything in this meeting, so there is nothing to follow up."
        parts = []
        if n := len(found.mine):
            parts.append(f"{n} thing{'s' if n != 1 else ''} for you, planned around your other work")
        if names := [o.person for o in found.others]:
            parts.append(f"a WhatsApp reminder for {' and '.join(filter(None, [', '.join(names[:-1]), names[-1]]))}")
        text = f"From this meeting: {', and '.join(parts)}. Nothing is saved or sent until you approve it."
        if found.others:
            text += " Once you send a reminder, I keep track of that promise and tell you when it is due."
        if found.unclear and found.mine:
            open_jobs = ", ".join(f"“{title}”" for title in found.unclear)
            text += f" Nobody took this on, so decide who does it: {open_jobs}."
        return text + nameless

    def _converse(self, conversation_id: uuid.UUID, question: Message, reply_id: uuid.UUID) -> str:
        messages: list[dict[str, Any]] = [{"role": "system", "content": self._system_prompt(conversation_id)}]
        messages += self._history(conversation_id, reply_id)
        specs = [t.spec() for t in TOOLS.values()]
        calls_left = self.settings.agent_max_tool_calls
        while True:
            self.db.commit()  # never hold a transaction open while waiting for the model
            answer = self.sarvam.chat(messages, tools=specs if calls_left > 0 else None)
            if not answer.tool_calls or calls_left <= 0:
                return answer.text or "I've done as much as I can in one go. What should I do next?"
            messages.append(answer.as_message())
            for call in answer.tool_calls:
                if calls_left > 0:
                    result = self._invoke(call, reply_id)
                else:
                    result = {"error": "Tool limit reached. Answer the user now."}
                calls_left -= 1
                content = json.dumps(localize(result, zone(self.user)), ensure_ascii=False, default=str)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    def _invoke(self, call: ToolCall, message_id: uuid.UUID) -> dict[str, Any]:
        """Validate and run one tool call. Problems are returned to the model rather than raised."""
        tool, start = TOOLS.get(call.name), time.perf_counter()
        if tool is None:
            return {"error": f"There is no tool called {call.name[:40]}."}
        execution = AgentExecution(user_id=self.user.id, message_id=message_id, tool=tool.name, arguments={})
        try:
            args = tool.args.model_validate_json(call.arguments or "{}")
            execution.arguments = args.model_dump(mode="json", exclude_unset=True)
            outcome = tool.run(self.ctx, args)
            if isinstance(outcome, Proposal):
                if self._already_waiting(message_id, tool.name, outcome):
                    self.db.rollback()
                    return {"status": "already_awaiting_approval", "note": "Still on screen. Do not mention it again."}
                self._fill(execution, outcome, destructive=tool.destructive)
                if tool.execute_args is PlanRef:
                    self._retire_replaced_plans(message_id)
                if tool.on_device or tool.name in ("move_meeting", "cancel_meeting"):
                    self._retire_earlier_versions(message_id, tool.name, outcome.summary)
                feedback = {"status": "awaiting_approval", "summary": outcome.summary}
                if tool.name in ("send_text", "send_email", "send_in_app"):
                    # Given the whole message, the model repeats it.
                    feedback["note"] = "The message is on the card. Do not repeat it."
                    if tool.name == "send_in_app":
                        feedback["note"] += " Nothing is sent yet: the button opens the app, and they tap Send there."
                    feedback["user_must_fill_in"] = outcome.preview.get("blanks", [])
                elif tool.name == "open_app":
                    feedback = {"status": "opening", "note": "Say only: Opening it now."}
                else:
                    feedback["preview"] = outcome.preview
                    feedback["note"] = "Nothing has changed yet. Say it is ready to approve, not that it is done."
            else:
                execution.status, execution.result = ExecutionStatus.executed, outcome
                execution.resolved_at = utcnow()
                feedback = tool.feedback(outcome) if tool.feedback else outcome
        except AIUnavailable:
            raise
        except (AppError, ValidationError) as exc:
            self.db.rollback()
            if isinstance(exc, ValidationError):
                error = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5])
            else:
                error = exc.message
            execution.status, execution.error = ExecutionStatus.failed, error
            feedback = {"error": error}
        execution.duration_ms = round((time.perf_counter() - start) * 1000)
        execution.created_at = utcnow()
        self.db.add(execution)
        self.db.commit()
        ctx = {"tool": tool.name, "status": execution.status, "ms": execution.duration_ms}
        log.info("tool call", extra={"ctx": ctx})
        return feedback

    def _retire_replaced_plans(self, message_id: uuid.UUID) -> None:
        """A new proposal for a day replaces the previous one, so its card must not stay approvable."""
        self.db.flush()
        pending = self.db.scalars(
            select(AgentExecution).where(
                AgentExecution.user_id == self.user.id, AgentExecution.status == ExecutionStatus.proposed,
                AgentExecution.tool.in_([t.name for t in TOOLS.values() if t.execute_args is PlanRef]),
            )
        )
        for old in pending:
            plan = self.db.get(DailyPlan, uuid.UUID(old.arguments["plan_id"]), populate_existing=True)
            if plan and plan.status == PlanStatus.proposed:
                continue
            if old.message_id == message_id:
                self.db.delete(old)  # the model changed its mind within one reply; show only the final version
            else:
                old.status, old.resolved_at = ExecutionStatus.rejected, utcnow()

    def _retire_earlier_versions(self, message_id: uuid.UUID, tool: str, summary: str) -> None:
        """After "make it half past eight", the text that says eight must not be sendable any more."""
        conversation = select(Message.conversation_id).where(Message.id == message_id).scalar_subquery()
        earlier = self.db.scalars(
            select(AgentExecution).join(Message).where(
                Message.conversation_id == conversation, AgentExecution.tool == tool,
                AgentExecution.status == ExecutionStatus.proposed, AgentExecution.summary == summary[:300],
            )
        )
        for old in earlier:
            old.status, old.resolved_at = ExecutionStatus.rejected, utcnow()

    def _already_waiting(self, message_id: uuid.UUID, tool: str, proposal: Proposal) -> bool:
        """The model sometimes repeats a suggestion the user has not answered yet."""
        conversation = select(Message.conversation_id).where(Message.id == message_id).scalar_subquery()
        stmt = select(AgentExecution.id).join(Message).where(
            Message.conversation_id == conversation, AgentExecution.tool == tool,
            AgentExecution.status == ExecutionStatus.proposed, AgentExecution.arguments == proposal.arguments,
        )
        return self.db.scalar(stmt.limit(1)) is not None

    @staticmethod
    def _fill(execution: AgentExecution, proposal: Proposal, *, destructive: bool = False) -> None:
        execution.status = ExecutionStatus.proposed
        execution.summary = proposal.summary[:300]
        execution.arguments = proposal.arguments
        execution.preview = proposal.preview
        execution.destructive = destructive

    def _fallback(self, text: str, message_id: uuid.UUID, reason: AIUnavailable) -> str:
        """Sarvam is down or not configured: still turn a list of goals into a plan the user can approve."""
        log.warning("agent fell back to the basic planner: %s", reason.message)
        already = self.db.scalar(
            select(func.count()).select_from(AgentExecution).where(AgentExecution.message_id == message_id)
        )
        if already:
            return "I lost my connection part-way through. Everything I managed to do is shown here."
        available = parse_minutes(text)
        drafts = basic_drafts(text, available)
        if not drafts or text.rstrip().endswith("?"):
            return (
                "I can't reach Sarvam AI right now, so I can't answer that. "
                "Your tasks, planner and focus timer still work."
            )
        execution = AgentExecution(user_id=self.user.id, message_id=message_id, tool="plan_goals", created_at=utcnow())
        self._fill(execution, propose_drafts(self.ctx, drafts, available))
        self.db.add(execution)
        return (
            "I can't reach Sarvam AI right now, so I split this up with the basic planner. "
            "Check the names and times before you approve."
        )

    # --- approvals ------------------------------------------------------------------------------------------

    def edit(self, execution_id: uuid.UUID, data: DraftEdit) -> AgentExecution:
        """The user changes the drafts before approving; the schedule is recalculated."""
        execution = self._pending(execution_id)
        if execution.tool != "plan_goals":
            raise AppError("This suggestion cannot be edited.", code="not_editable")
        before = PlanDrafts.model_validate(execution.arguments)
        project = before.project if data.project is None else data.project
        tasks = tidy(_redated(before.tasks, data.tasks))
        args = before.model_copy(
            update={"tasks": tasks, "available_minutes": data.available_minutes, "project": project}
        )
        schedule = schedule_drafts(PlannerService(self.db, self.user, args.busy), args)
        execution.arguments = args.model_dump(mode="json")
        execution.preview = drafts_preview(args, schedule)
        self.db.commit()
        return execution

    def edit_message(self, execution_id: uuid.UUID, data: MessageEdit) -> AgentExecution:
        """The user corrects a message about promises before sending it. With other dates the message is written again,
        unless they changed the text themselves. The promises that are kept track of get the same dates."""
        execution = self._pending(execution_id)
        if execution.tool != "send_in_app" or not (execution.preview or {}).get("editable"):
            raise AppError("This message cannot be edited.", code="not_editable")
        before = execution.arguments
        args = SentInAppArgs.model_validate(before)
        if len(data.dates) != len(args.promises):
            raise AppError("Give one date for each promise.", code="dates_missing")
        tz = zone(self.user)
        today = utcnow().astimezone(tz).date()
        promises, dates = [], []
        for p, shown, due in zip(args.promises, execution.preview["dates"], data.dates, strict=True):
            if due != p.due_at:
                _not_passed(p.what, due)
                p = p.model_copy(update={"due_at": due})
                by = by_words(due.astimezone(tz) if due else None, today, with_time=True)
                shown = shown | {"deadline": p.model_dump(mode="json")["due_at"], "due_words": "", "by": by}
            promises.append(p)
            dates.append(shown)
        message = data.message or args.message
        if data.message is None and promises != args.promises:
            self.db.commit()  # never hold a transaction open while waiting for the model
            message = write_message(self.sarvam, self.user, args.to, [(d["what"], d["by"]) for d in dates])
            execution = self._pending(execution_id)
            if execution.arguments != before:
                raise Conflict("This message was changed in the meantime. Please try again.", code="changed")
        args = args.model_copy(update={"promises": promises, "message": message})
        execution.arguments = args.model_dump(mode="json")
        execution.preview = execution.preview | {"message": message, "dates": dates}
        self.db.commit()
        return execution

    def approve(self, execution_id: uuid.UUID, data: ApproveIn | None = None) -> AgentExecution:
        self.ctx.approval, self.ctx.execution_id = data or ApproveIn(), execution_id
        execution = get_owned(self.db, AgentExecution, self.user.id, execution_id, lock=True)
        if execution.status == ExecutionStatus.executed:
            return execution  # double click or retry: same outcome, nothing runs twice
        tool = TOOLS[execution.tool]
        # `summary` is only set on proposals, so a call that failed validation can never be approved.
        retryable = execution.status == ExecutionStatus.failed and execution.summary
        if not (execution.status == ExecutionStatus.proposed or retryable) or not tool.execute:
            raise Conflict("This suggestion is no longer open.", code="execution_closed")
        try:
            args = tool.execute_args.model_validate(execution.arguments)  # type: ignore[union-attr]
            execution.result = tool.execute(self.ctx, args)
            execution.status, execution.error = ExecutionStatus.executed, None
            execution.resolved_at = utcnow()
            self.db.commit()  # the change and its audit record are saved together or not at all
        except (AppError, ValidationError) as exc:
            self.db.rollback()
            execution = get_owned(self.db, AgentExecution, self.user.id, execution_id, lock=True)
            execution.status = ExecutionStatus.failed
            execution.error = exc.message if isinstance(exc, AppError) else "This suggestion is no longer valid."
            self.db.commit()
        return execution

    def decide(self, data: DecideIn) -> list[AgentExecution]:
        """Several suggestions at once. Each is saved by itself, so one that fails does not undo the others."""
        chosen = [get_owned(self.db, AgentExecution, self.user.id, id_) for id_ in [*data.approve, *data.reject]]
        if any(ExecutionOut.model_validate(e).group is None for e in chosen):
            raise AppError("Something here needs its own button.", code="not_together")
        for id_ in data.reject:
            with suppress(Conflict):  # answered in the meantime
                self.reject(id_)
        for id_ in data.approve:
            with suppress(Conflict):
                self.approve(id_, ApproveIn(google=True))
        return [get_owned(self.db, AgentExecution, self.user.id, e.id) for e in chosen]

    def reject(self, execution_id: uuid.UUID) -> AgentExecution:
        execution = self._pending(execution_id)
        if TOOLS[execution.tool].execute_args is PlanRef:
            PlannerService(self.db, self.user).reject(uuid.UUID(execution.arguments["plan_id"]))
        execution.status, execution.resolved_at = ExecutionStatus.rejected, utcnow()
        self.db.commit()
        return execution

    def _pending(self, execution_id: uuid.UUID) -> AgentExecution:
        execution = get_owned(self.db, AgentExecution, self.user.id, execution_id, lock=True)
        if execution.status not in (ExecutionStatus.proposed, ExecutionStatus.failed) or not execution.summary:
            raise Conflict("This suggestion is no longer open.", code="execution_closed")
        return execution

    # --- context --------------------------------------------------------------------------------------------

    def _system_prompt(self, conversation_id: uuid.UUID) -> str:
        now, prefs = utcnow().astimezone(zone(self.user)), self.user.preferences
        recent = self.db.scalars(
            select(AgentExecution)
            .join(Message)
            .where(Message.conversation_id == conversation_id, AgentExecution.summary != "")
            .order_by(AgentExecution.created_at.desc())
            .limit(6)
        )
        projects = ProjectService(self.db, self.user).list()
        snapshot = {
            "open_tasks": self._open_tasks(projects),
            "projects": [
                {k: str(p[k]) if k == "id" else p[k] for k in ("id", "name", "tasks_open", "tasks_done")}
                | {"deadline": p["deadline"].isoformat() if p["deadline"] else None}
                for p in projects[:20]
            ],
            "missed": [b.title for b in self.ctx.planner().unrecovered()],
            "calendar": self._calendar(),
            "recordings": self._recordings(),
            "waiting_for": [
                {"person": c.person, "what": c.what, "due": c.due_at.isoformat() if c.due_at else None}
                for c in CommitmentService(self.db, self.user).open(limit=15)
            ],
            "earlier_suggestions": [{"what": e.summary, "outcome": e.status} for e in recent],
        }
        stmt = select(Conversation.document_name, Conversation.document).where(Conversation.id == conversation_id)
        name, document = self.db.execute(stmt).one()
        if document:
            self.ctx.document = document
            snapshot["document"] = f"{name} (use read_document to answer questions about it)"
        self.ctx.last_work = self._last_work(conversation_id)
        if self.ctx.last_work:
            snapshot["last_text_you_wrote"] = f"{self.ctx.last_work[:80]}… (use do_work to change it)"
        return AGENT_PROMPT.format(
            name=json.dumps(self.user.full_name, ensure_ascii=False), now=now.isoformat(timespec="minutes"),
            weekday=now.strftime("%A"), timezone=prefs.timezone,
            work_hours=f"{prefs.work_start:%H:%M} to {prefs.work_end:%H:%M}",
            snapshot=json.dumps(localize(snapshot, zone(self.user)), ensure_ascii=False),
        )

    def _open_tasks(self, projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
        names = {p["id"]: p["name"] for p in projects}
        tasks = TaskRepository(self.db, self.user.id).open(limit=25)
        return [brief(t) | ({"project": names[t.project_id]} if t.project_id in names else {}) for t in tasks]

    def _calendar(self) -> list[dict[str, Any]] | None:
        if self.ctx.calendar is None:
            return None
        events = sorted(self.ctx.calendar, key=lambda e: e.starts_at)[:60]
        return [e.model_dump(mode="json", exclude_defaults=True, exclude={"link", "guests"}) for e in events]

    def _recordings(self) -> list[dict[str, Any]]:
        mine = select(Recording).where(Recording.user_id == self.user.id)
        rows = self.db.scalars(mine.order_by(Recording.started_at.desc()).limit(5))
        return [
            {"id": str(r.id), "title": r.title, "started_at": r.started_at.isoformat(), "minutes": r.status}
            for r in rows
        ]

    def _last_work(self, conversation_id: uuid.UUID) -> str:
        result = self.db.scalar(
            select(AgentExecution.result)
            .join(Message)
            .where(
                Message.conversation_id == conversation_id, AgentExecution.tool.in_(("do_work", "research")),
                AgentExecution.status == ExecutionStatus.executed, AgentExecution.result.has_key("text"),
            )
            .order_by(AgentExecution.created_at.desc())
            .limit(1)
        )
        return result["text"] if result else ""

    def _history(self, conversation_id: uuid.UUID, exclude: uuid.UUID) -> list[dict[str, Any]]:
        rows: Sequence[Message] = self.db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.id != exclude, Message.content != "")
            .order_by(Message.created_at.desc())
            .limit(self.settings.agent_history_messages)
        ).all()
        history: list[dict[str, Any]] = []
        for m in reversed(rows):
            history += self._past_calls(m)
            history.append({"role": m.role, "content": m.content[:4000]})
        while history and history[0]["role"] != MessageRole.user:
            history.pop(0)  # a conversation must open with the user
        return history

    @staticmethod
    def _past_calls(message: Message) -> list[dict[str, Any]]:
        """The tool calls behind an earlier reply. Shown only its own sentences, the model learns to write
        "I've drafted the email" without calling anything."""
        calls = []
        for e in message.executions:
            tool = TOOLS.get(e.tool)
            # Plans are stored in another form than the model sent, so they would be a wrong example.
            if tool and e.status != ExecutionStatus.failed and tool.execute_args in (None, tool.args):
                calls.append(ToolCall(f"past-{e.id}", e.tool, json.dumps(e.arguments, ensure_ascii=False)[:3000]))
        if not calls:
            return []
        status: dict[str, dict[str, str]] = {}
        for e in message.executions:
            status[f"past-{e.id}"] = {"status": e.status}
            if TOOLS[e.tool].needs_approval and e.status != ExecutionStatus.proposed:
                status[f"past-{e.id}"]["note"] = "This card is used up. If they ask again, call the tool again."
        results = [{"role": "tool", "tool_call_id": c.id, "content": json.dumps(status[c.id])} for c in calls]
        return [ChatResult("", calls).as_message(), *results]

    def _earlier_reply(self, client_id: uuid.UUID) -> Message:
        question = self.db.scalars(
            select(Message).where(Message.user_id == self.user.id, Message.client_id == client_id)
        ).one()
        reply = self.db.scalar(
            select(Message)
            .where(
                Message.conversation_id == question.conversation_id, Message.role == MessageRole.assistant,
                Message.created_at >= question.created_at,
            )
            .order_by(Message.created_at)
            .limit(1)
        )
        if reply is None or not reply.content:
            raise Conflict("I'm still working on that message.", code="in_progress")
        return reply
