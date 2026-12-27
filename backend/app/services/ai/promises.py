"""Finds what was promised in a meeting: by the user, and by the others."""

import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher
from itertools import pairwise
from time import monotonic
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, BeforeValidator, ValidationError

from app.agents.prompts import CORRECTIONS_PROMPT, NAMES_PROMPT, PROMISES_PROMPT
from app.core.clock import utcnow, zone
from app.models import Recording, User
from app.schemas.commitments import Owed
from app.schemas.planner import TaskDraft
from app.services.ai.goal_planner import tidy
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
AHEAD = 21  # days the model can choose a deadline from
END_OF_DAY = time(17)
LINE = re.compile(r"(Speaker \d+): .*")
PATIENCE = 25  # seconds after which there is no further attempt


class FollowUp(BaseModel):
    person: str
    message: str


class Reminder(FollowUp):
    promises: list[Owed]


class _Name(BaseModel):
    line: int
    name: str
    kind: str
    weight: int = 1


class _Names(BaseModel):
    found: list[_Name]


class _Promise(BaseModel):
    sentence: int
    who: str
    title: str
    steps: list[str]
    minutes: int
    priority: str
    day: Annotated[date | None, BeforeValidator(lambda v: v.split()[-1] if v else None)]  # "Friday 2027-01-01"
    before: bool
    time: str | None


class _Answer(BaseModel):
    promises: list[_Promise]
    messages: list[FollowUp]


class _Correction(BaseModel):
    sentence: int
    corrections: list[int]
    who: str
    said: str


class _Corrections(BaseModel):
    sentences: list[_Correction]


class Promises(BaseModel):
    mine: list[TaskDraft] = []
    unclear: list[str] = []  # titles in `mine` for which nobody was named
    others: list[Reminder] = []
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


CORRECTIONS_SCHEMA = _object(
    sentences={
        "type": "array", "maxItems": 60,
        "items": _object(
            sentence={"type": "integer"}, corrections={"type": "array", "maxItems": 10, "items": {"type": "integer"}},
            who=TEXT, said=TEXT,
        ),
    },
)


def _schema(days: list[date]) -> dict[str, Any]:
    """The days are a fixed choice, so that the model cannot make up a date. They begin with the weekday: measured on
    sarvam-105b, a bare date was sometimes a day or two beside the weekday that was said."""
    promise = _object(
        sentence={"type": "integer"}, who=TEXT, title=TEXT, steps={"type": "array", "maxItems": 4, "items": TEXT},
        minutes={"type": "integer"}, priority={"type": "string", "enum": ["low", "medium", "high", "urgent"]},
        day={"anyOf": [{"type": "string", "enum": [f"{d:%A} {d}" for d in days]}, {"type": "null"}]},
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
    transcript = with_names(sarvam, recording.transcript[:60_000], user)
    sentences, quotes = _corrected(sarvam, user, _sentences(transcript), corrections(recording))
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
    while not (answers := _ask_twice(sarvam, messages, schema, _Answer, 1200 + 80 * len(sentences))):
        if monotonic() - started > PATIENCE:
            raise AIUnavailable("The assistant could not read the promises in this meeting. Please try again.")
    found = max(answers, key=lambda a: len(a.promises))
    real = [p for p in found.promises if p.title.strip()]
    mine = [p for p in real if _nobody(p.who) or _is_user(p.who, user)][:12]
    owed: dict[str, list[Owed]] = {}
    for p in real:
        if p not in mine:
            due, said = _due(p, tz), _said(p, quotes)
            promise = Owed(what=p.title.strip()[:200], quote=said, meeting=recording.title[:200], due_at=due)
            owed.setdefault(p.who.strip().casefold(), []).append(promise)
    return Promises(
        mine=tidy([_draft(n, p, tz, quotes) for n, p in enumerate(mine, 1)]),
        unclear=[p.title for p in mine if _nobody(p.who)],
        others=_one_each(found.messages, owed),
        nameless=[p.title for p in real if p.who.casefold().startswith("speaker")][:5],
    )


def _corrected(
    sarvam: SarvamService, user: User, sentences: list[tuple[str, str]], changed: list[dict[str, str]]
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """The sentences as they should have been said, and what to quote for each: the user's own line if it was corrected.
    This is a step of its own. Measured on sarvam-105b: given the corrections while it looks for the promises, the model
    often keeps the old day, or loses other promises."""
    if not changed:
        return sentences, sentences
    context = {
        "transcript": [f"{n}. {who}: {said}" for n, (who, said) in enumerate(sentences, 1)],
        "corrections": [{"number": n} | c for n, c in enumerate(changed, 1)],
    }
    messages = [
        {"role": "system", "content": CORRECTIONS_PROMPT.format(user=user.full_name)},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    answers = _ask_twice(sarvam, messages, CORRECTIONS_SCHEMA, _Corrections, 600 + 200 * len(changed))
    if not answers:
        raise AIUnavailable("The assistant could not read your corrections to this meeting. Please try again.")
    result = [*zip(sentences, sentences, strict=True)]  # each one with its quote
    people = {who for who, _ in sentences} | {user.full_name, user.full_name.split()[0]}
    done: set[int] = set()
    # The second answer only counts for what the first one left out.
    for answer in sorted(answers, key=lambda a: -len({n for s in a.sentences for n in s.corrections})):
        before = {*done}
        for s in answer.sentences:
            numbers = [n for n in s.corrections if 1 <= n <= len(changed)]
            # An added line is a sentence of its own. The model may say it is part of another one, and then forget it.
            numbers = [n for n in numbers if changed[n - 1]["was"]] or numbers
            numbers = [n for n in numbers if n not in before]
            who = s.who.strip()
            said = " ".join(s.said.split()).removeprefix(f"{who}: ")
            if not numbers or not said:
                continue
            quote = " ".join(_bare(changed[n - 1]["now"]) for n in numbers)
            if not any(changed[n - 1]["was"] for n in numbers):  # an added line never takes the place of a sentence
                named = quote.partition(": ")[0]
                result.append(((who or (named if named in people else "?"), said), (who, quote)))
            elif 1 <= s.sentence <= len(sentences):
                old_who, old = sentences[s.sentence - 1]
                who = who or old_who
                if (who, said.rstrip(".")) == (old_who, old.rstrip(".")):
                    continue  # nothing was corrected here, so it keeps its own quote
                result[s.sentence - 1] = (who, said), (who, quote)
            else:
                continue
            done.update(numbers)
    for n, c in enumerate(changed, 1):
        if n not in done and not c["was"]:
            who, colon, said = _bare(c["now"]).partition(": ")
            result.append(((who, said) if colon else ("?", who), ("", _bare(c["now"]))))
    return [said for said, _ in result], [quote for _, quote in result]


def _bare(line: str) -> str:
    return line.lstrip("-•* ")


def corrections(recording: Recording) -> list[dict[str, str]]:
    """The lines of the minutes that the user changed or added. A line they removed may only have been too long to send,
    so it says nothing about the promise."""
    if recording.drafted is None:
        return []
    old, new = ([x.strip() for x in text.splitlines() if x.strip()] for text in (recording.drafted, recording.minutes))
    changed: list[tuple[str, str]] = []
    for kind, a, b, c, d in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if kind == "replace" and b - a == d - c:
            changed += zip(old[a:b], new[c:d], strict=True)
        elif kind in ("replace", "insert"):
            changed += [(_most_like(now, old[a:b][:40]), now) for now in new[c:d][:40]]
    return [{"was": was[:1000], "now": now[:1000]} for was, now in changed[:40]]


def _most_like(line: str, others: list[str]) -> str:
    """The line that this one was made from, or nothing if it is a new one."""
    alike = [(SequenceMatcher(None, line, other, autojunk=False).ratio(), other) for other in others]
    ratio, other = max(alike, default=(0, ""))
    return other if ratio > 0.6 else ""


def _ask_twice[T: BaseModel](
    sarvam: SarvamService, messages: list, schema: dict, kind: type[T], tokens: int
) -> list[T]:
    """The usable answers to the same question, asked twice at once. One answer in four misses something, and asking
    twice takes no longer. `tokens` is generous for a good answer, and stops one that goes round in circles early."""

    def ask(_: int) -> T | None:
        try:
            return kind.model_validate_json(sarvam.chat(messages, schema=schema, max_tokens=min(tokens, 8192)).text)
        except (ValidationError, AIUnavailable) as exc:
            log.warning("unusable answer about promises: %s", type(exc).__name__)
            return None

    with ThreadPoolExecutor(2) as pool:
        return [a for a in pool.map(ask, range(2)) if a]


def with_names(sarvam: SarvamService, transcript: str, user: User) -> str:
    """Puts names in place of "Speaker 2" where the meeting shows them. The model only finds who is spoken to, which it
    does well. Who that must be, from the lines before and after, is worked out here, which it does badly."""
    lines = [LINE.match(x) for x in transcript.splitlines() if LINE.match(x)]
    if len({x[1] for x in lines}) < 2 or len(lines) < len(transcript.splitlines()):
        return transcript  # one voice, or the names are already in place
    numbered = "\n".join(f"{n}. {x[0]}" for n, x in enumerate(lines, 1))
    messages = [{"role": "system", "content": NAMES_PROMPT.format(user=user.full_name)}]
    messages.append({"role": "user", "content": numbered})
    answers = _ask_twice(sarvam, messages, NAMES_SCHEMA, _Names, 600 + 40 * len(lines))
    found = [f for answer in answers for f in answer.found]
    for n, first, second in _run_together(found, [x[0] for x in lines], user):
        found = [f for f in found if f.line != n or not {*f.name.split()} & {first, second}]
        # Worked out from the text, so it counts for more than what the model says about the lines around it.
        found.append(_Name(line=n, name=first, kind="reply", weight=5))
        found.append(_Name(line=n, name=second, kind="question", weight=5))
        transcript = re.sub(rf"\b{re.escape(first)} {re.escape(second)}\b[.,]?", f"{first}. {second},", transcript)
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
            votes.setdefault(lines[there][1], Counter())[name] += f.weight
    names: dict[str, str] = {}
    for speaker, counted in votes.items():
        best = counted.most_common(2)
        if len(best) == 1 or best[0][1] > best[1][1]:  # leave out a speaker who could be either of two people
            names[speaker] = best[0][0]
    twice = {n for n, times in Counter(names.values()).items() if times > 1}
    names = {speaker: n for speaker, n in names.items() if n not in twice}
    return re.sub(r"(?m)^Speaker \d+(?=:)", lambda m: names.get(m[0], m[0]), transcript)


def _run_together(found: list[_Name], lines: list[str], user: User) -> list[tuple[int, str, str]]:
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
    pairs = []
    for n, line in enumerate(lines, 1):
        words = re.sub(r"([^\w\s])", r" \1 ", line).split()
        for first, second in pairwise(words):
            a, b = first.casefold(), second.casefold()
            if a != b and {a, b} <= known and a not in map(str.casefold, own):
                pairs.append((n, first, second))
    return pairs


def _nobody(who: str) -> bool:
    return who.strip().casefold() in ("", "nobody", "unknown", "null", "none")


def _is_user(who: str, user: User) -> bool:
    who, name = who.strip().casefold(), user.full_name.casefold()
    return who == name or who.split()[0] == name.split()[0]


def _due(p: _Promise, tz: ZoneInfo) -> datetime | None:
    day = p.day - timedelta(days=1) if p.day and p.before else p.day
    return datetime.combine(day, time_of(p.time), tz) if day else None


def _said(p: _Promise, sentences: list[tuple[str, str]]) -> str:
    return sentences[p.sentence - 1][1][:500] if 1 <= p.sentence <= len(sentences) else ""


def _draft(n: int, m: _Promise, tz: ZoneInfo, sentences: list[tuple[str, str]]) -> TaskDraft:
    said = _said(m, sentences)
    return TaskDraft(
        ref=str(n), title=m.title.strip()[:200], category="Work",
        description=f"From the meeting: “{said}”" if said else "",
        priority=m.priority, estimated_minutes=max(5, min(240, round(m.minutes / 5) * 5)),
        deadline=_due(m, tz),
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


def time_of(text: str | None) -> time:
    try:
        return time.fromisoformat(text or "").replace(tzinfo=None)
    except ValueError:
        return END_OF_DAY


def _one_each(messages: list[FollowUp], owed: dict[str, list[Owed]]) -> list[Reminder]:
    """One message for each person who promised something, and none to a "Speaker 2" whom nobody could look up."""
    people: dict[str, Reminder] = {}
    for m in messages:
        person, message = m.person.strip()[:100], m.message.strip()[:2000]
        name = person.casefold()
        if message and name in owed and not name.startswith("speaker"):
            people.setdefault(name, Reminder(person=person, message=message, promises=owed[name]))
    return list(people.values())[:5]


def days_needed(drafts: list[TaskDraft], user: User) -> int:
    """Up to the last deadline, but at least two days and at most a week."""
    tz = zone(user)
    today = utcnow().astimezone(tz).date()
    due = [d.deadline.astimezone(tz).date() for d in drafts if d.deadline]
    last = max(due, default=today + timedelta(days=2))
    return max(2, min(7, (last - today).days + 1))
