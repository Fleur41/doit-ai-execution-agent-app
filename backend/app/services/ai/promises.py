"""Finds what was promised in a meeting: by the user, and by the others."""

import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from app.agents.prompts import NAMES_PROMPT, PROMISES_PROMPT
from app.core.clock import utcnow, zone
from app.models import Recording, User
from app.schemas.planner import TaskDraft
from app.services.ai.goal_planner import tidy
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
AHEAD = 21  # days the model can choose a deadline from
END_OF_DAY = time(17)
LINE = re.compile(r"(Speaker \d+): .*")
PATIENCE = 6  # seconds after which there is no further attempt


class FollowUp(BaseModel):
    person: str
    message: str


class _Name(BaseModel):
    line: int
    name: str
    kind: str


class _Names(BaseModel):
    found: list[_Name]


class _Promise(BaseModel):
    sentence: int
    who: str
    title: str
    steps: list[str]
    minutes: int
    priority: str
    day: date | None
    before: bool
    time: str | None


class _Answer(BaseModel):
    promises: list[_Promise]
    messages: list[FollowUp]


class Promises(BaseModel):
    mine: list[TaskDraft] = []
    unclear: list[str] = []  # titles in `mine` for which nobody was named
    others: list[FollowUp] = []
    nameless: list[str] = []  # what a speaker promised whose name was never said


def _object(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


TEXT = {"type": "string"}
NAMES_SCHEMA = _object(
    found={
        "type": "array", "maxItems": 60,
        "items": _object(
            line={"type": "integer"}, words=TEXT, name=TEXT,
            kind={"type": "string", "enum": ["reply", "question", "mention"]},
        ),
    },
)


def _schema(days: list[date]) -> dict[str, Any]:
    """The days are a fixed choice, so that the model cannot make up a date."""
    promise = _object(
        sentence={"type": "integer"}, who=TEXT, title=TEXT, steps={"type": "array", "maxItems": 4, "items": TEXT},
        minutes={"type": "integer"}, priority={"type": "string", "enum": ["low", "medium", "high", "urgent"]},
        day={"anyOf": [{"type": "string", "enum": [d.isoformat() for d in days]}, {"type": "null"}]},
        before={"type": "boolean"}, time={"anyOf": [TEXT, {"type": "null"}]},
    )
    return _object(
        promises={"type": "array", "maxItems": 20, "items": promise},
        messages={"type": "array", "maxItems": 8, "items": _object(person=TEXT, message=TEXT)},
    )


def find_promises(sarvam: SarvamService, user: User, recording: Recording) -> Promises:
    tz = zone(user)
    first = recording.started_at.astimezone(tz).date()
    days = [first + timedelta(days=n) for n in range(AHEAD)]
    transcript = _with_names(sarvam, recording.transcript[:60_000], user)
    sentences = _sentences(transcript)
    context = {
        "user": user.full_name,
        "meeting": recording.title,
        "meeting_day": f"{first:%A} {first}",
        "calendar": [f"{d:%A} {d}" for d in days],
        "transcript": [f"{n}. {who}: {said}" for n, (who, said) in enumerate(sentences, 1)],
    }
    messages = [
        {"role": "system", "content": PROMISES_PROMPT.format(language=user.preferences.language)},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    schema = _schema(days)
    started = monotonic()
    while not (answers := _ask_twice(sarvam, messages, schema, _Answer)):
        if monotonic() - started > PATIENCE:
            raise AIUnavailable("The assistant could not read the promises in this meeting. Please try again.")
    found = max(answers, key=lambda a: len(a.promises))
    real = [p for p in found.promises if p.title.strip()]
    mine = [p for p in real if _nobody(p.who) or _is_user(p.who, user)][:12]
    owners = {p.who.strip().casefold() for p in real if p not in mine}
    return Promises(
        mine=tidy([_draft(n, p, tz, sentences) for n, p in enumerate(mine, 1)]),
        unclear=[p.title for p in mine if _nobody(p.who)],
        others=_one_each(found.messages, owners),
        nameless=[p.title for p in real if p.who.casefold().startswith("speaker")][:5],
    )


def _ask_twice[T: BaseModel](sarvam: SarvamService, messages: list, schema: dict, kind: type[T]) -> list[T]:
    """The usable answers to the same question, asked twice at once. One answer in four misses something, and asking
    twice takes no longer."""

    def ask(_: int) -> T | None:
        try:
            return kind.model_validate_json(sarvam.chat(messages, schema=schema, max_tokens=4096).text)
        except (ValidationError, AIUnavailable) as exc:
            log.warning("unusable answer about promises: %s", type(exc).__name__)
            return None

    with ThreadPoolExecutor(2) as pool:
        return [a for a in pool.map(ask, range(2)) if a]


def _with_names(sarvam: SarvamService, transcript: str, user: User) -> str:
    """Puts names in place of "Speaker 2" where the meeting shows them. The model only finds who is spoken to, which it
    does well. Who that must be, from the lines before and after, is worked out here, which it does badly."""
    lines = [LINE.match(x) for x in transcript.splitlines() if LINE.match(x)]
    numbered = "\n".join(f"{n}. {x[0]}" for n, x in enumerate(lines, 1))
    messages = [{"role": "system", "content": NAMES_PROMPT.format(user=user.full_name)}]
    messages.append({"role": "user", "content": numbered})
    answers = _ask_twice(sarvam, messages, NAMES_SCHEMA, _Names)
    found = _run_together([f for answer in answers for f in answer.found], [x[0] for x in lines], user)
    votes: dict[str, Counter[str]] = {}
    for f in found:
        step = {"reply": -1, "question": 1}.get(f.kind)
        name = f.name.strip()
        if step is None or not name or not 1 <= f.line <= len(lines):
            continue
        if name.casefold() not in lines[f.line - 1][0].casefold():
            continue
        here, there = f.line - 1, f.line - 1 + step
        if 0 <= there < len(lines) and lines[there][1] != lines[here][1]:
            votes.setdefault(lines[there][1], Counter())[name] += 1
    names: dict[str, str] = {}
    for speaker, counted in votes.items():
        best = counted.most_common(2)
        if len(best) == 1 or best[0][1] > best[1][1]:  # leave out a speaker who could be either of two people
            names[speaker] = best[0][0]
    twice = {n for n, times in Counter(names.values()).items() if times > 1}
    names = {speaker: n for speaker, n in names.items() if n not in twice}
    return re.sub(r"(?m)^Speaker \d+(?=:)", lambda m: names.get(m[0], m[0]), transcript)


def _run_together(found: list[_Name], lines: list[str], user: User) -> list[_Name]:
    """ "Thank you Daniel. Asha, can you…" is often written down as "Thank you, Daniel Asha. Can you…". Two known names
    with only a space between them are therefore two people: the first is thanked, the second is asked."""
    own = user.full_name.split()
    known = {own[0].casefold()}
    for f in found:
        words = f.name.casefold().split()
        if len(words) == 2 and words[1] == own[0].casefold():
            known.add(words[0])
        elif len(words) == 1:
            known.add(words[0])
    for n, line in enumerate(lines, 1):
        words = re.sub(r"([^\w\s])", r" \1 ", line).split()
        for first, second in pairwise(words):
            a, b = first.casefold(), second.casefold()
            if a == b or not {a, b} <= known or a in map(str.casefold, own):
                continue
            found = [f for f in found if f.line != n or not {*f.name.casefold().split()} & {a, b}]
            found += [_Name(line=n, name=first, kind="reply"), _Name(line=n, name=second, kind="question")]
    return found


def _nobody(who: str) -> bool:
    return who.strip().casefold() in ("", "nobody", "unknown", "null", "none")


def _is_user(who: str, user: User) -> bool:
    who, name = who.strip().casefold(), user.full_name.casefold()
    return who == name or who.split()[0] == name.split()[0]


def _draft(n: int, m: _Promise, tz: ZoneInfo, sentences: list[tuple[str, str]]) -> TaskDraft:
    day = m.day - timedelta(days=1) if m.day and m.before else m.day
    said = sentences[m.sentence - 1][1] if 1 <= m.sentence <= len(sentences) else ""
    return TaskDraft(
        ref=str(n), title=m.title.strip()[:200], category="Work",
        description=f"From the meeting: “{said[:500]}”" if said else "",
        priority=m.priority, estimated_minutes=max(5, min(240, round(m.minutes / 5) * 5)),
        deadline=datetime.combine(day, _time(m.time), tz) if day else None,
        steps=[s.strip()[:200] for s in m.steps if s.strip()][:4], depends_on=[],
    )


def _sentences(transcript: str) -> list[tuple[str, str]]:
    """Who said what, one sentence at a time. The model then points at a sentence, so a quote is always exact."""
    found = []
    for line in transcript.splitlines():
        who, colon, said = line.partition(": ")
        for sentence in re.split(r"(?<=[.!?।])\s+", (said if colon else line).strip()):
            if sentence:
                found.append((who if colon else "?", sentence))
    return found


def _time(text: str | None) -> time:
    try:
        return time.fromisoformat(text or "").replace(tzinfo=None)
    except ValueError:
        return END_OF_DAY


def _one_each(messages: list[FollowUp], owners: set[str]) -> list[FollowUp]:
    """One message for each person who promised something, and none to a "Speaker 2" whom nobody could look up."""
    people: dict[str, FollowUp] = {}
    for m in messages:
        person, message = m.person.strip()[:100], m.message.strip()[:2000]
        name = person.casefold()
        if message and name in owners and not name.startswith("speaker"):
            people.setdefault(name, FollowUp(person=person, message=message))
    return list(people.values())[:5]


def days_needed(drafts: list[TaskDraft], user: User) -> int:
    """Up to the last deadline, but at least two days and at most a week."""
    tz = zone(user)
    today = utcnow().astimezone(tz).date()
    due = [d.deadline.astimezone(tz).date() for d in drafts if d.deadline]
    last = max(due, default=today + timedelta(days=2))
    return max(2, min(7, (last - today).days + 1))
