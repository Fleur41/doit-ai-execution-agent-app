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
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from app.agents.prompts import CORRECTIONS_PROMPT, NAMES_PROMPT, PROMISES_PROMPT, THANKS_PROMPT
from app.core.clock import utcnow, zone
from app.models import Recording, User
from app.schemas.commitments import Owed
from app.schemas.planner import TaskDraft
from app.services.ai.doer import blanks
from app.services.ai.goal_planner import tidy
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.ai")
AHEAD = 21  # days the model can choose a deadline from
END_OF_DAY = time(17)
LINE = re.compile(r"(Speaker \d+): .*")
# By name: with a code such as "en-IN", the model sometimes wrote a message in Tamil or in a mix (measured).
LANGUAGES = {
    "en-IN": "English", "hi-IN": "Hindi", "bn-IN": "Bengali", "ta-IN": "Tamil", "te-IN": "Telugu", "gu-IN": "Gujarati",
    "kn-IN": "Kannada", "ml-IN": "Malayalam", "mr-IN": "Marathi", "pa-IN": "Punjabi", "od-IN": "Odia",
}
PATIENCE = 25  # seconds after which there is no further attempt


class Reminder(BaseModel):
    person: str
    message: str
    promises: list[Owed]
    due_words: list[str]  # for each promise, what its deadline was worked out from
    by: list[str]  # for each promise, its deadline as the message says it


class _Owed(NamedTuple):
    person: str
    promise: Owed
    due_words: str
    by: str  # the deadline in words, and only as exact as it was said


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
    when: str = ""  # copying these words first makes `day` and `before` right (measured)
    day: str | None  # one of _days
    before: bool
    time: str | None


class _Answer(BaseModel):
    promises: list[_Promise]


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


def _days(meeting: date) -> dict[str, date]:
    """What the model can answer for a day, and the date that it is. It only repeats the word that was said, and a
    weekday is always the next one. Measured on sarvam-105b: when it chose dates itself, it was often days off."""
    days = [meeting + timedelta(days=n) for n in range(AHEAD)]
    words = {"today": days[0], "tomorrow": days[1]} | {f"{d:%A}": d for d in days[1:8]}
    monday = 7 - meeting.weekday()
    words["weekend"] = words["Sunday"]
    words |= {f"{d:%A} next week": d for d in days[monday:monday + 7]}
    return words | {f"{d.day} {d:%B}": d for d in days}


def _schema(days: list[str]) -> dict[str, Any]:
    promise = _object(
        sentence={"type": "integer"}, who=TEXT, title=TEXT, steps={"type": "array", "maxItems": 4, "items": TEXT},
        minutes={"type": "integer"}, priority={"type": "string", "enum": ["low", "medium", "high", "urgent"]},
        when=TEXT, day={"anyOf": [{"type": "string", "enum": days}, {"type": "null"}]},
        before={"type": "boolean"}, time={"anyOf": [TEXT, {"type": "null"}]},
    )
    return _object(promises={"type": "array", "maxItems": 20, "items": promise})


def find_promises(sarvam: SarvamService, user: User, recording: Recording) -> Promises:
    tz = zone(user)
    first = recording.started_at.astimezone(tz).date()
    days = _days(first)
    transcript = with_names(sarvam, recording.transcript[:60_000], user)
    sentences, quotes = _corrected(sarvam, user, _sentences(transcript), corrections(recording))
    context = {
        "user": user.full_name,
        "meeting": recording.title,
        "meeting_day": f"{first:%A} {first}",
        "calendar": [f"{d:%A} {d.day} {d:%B}" for d in sorted({*days.values()})],
        "transcript": [f"{n}. {who}: {said}" for n, (who, said) in enumerate(sentences, 1)],
    }
    messages = [
        {"role": "system", "content": PROMISES_PROMPT.format(language=user.preferences.language)},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    schema = _schema([*days])
    started = monotonic()
    while not (answers := _ask_twice(sarvam, messages, schema, _Answer, 1200 + 80 * len(sentences))):
        if monotonic() - started > PATIENCE:
            raise AIUnavailable("The assistant could not read the promises in this meeting. Please try again.")
    found = max(answers, key=lambda a: len(a.promises))
    real = [p for p in found.promises if p.title.strip()]
    mine = [p for p in real if _nobody(p.who) or _is_user(p.who, user)][:12]
    owed: dict[str, list[_Owed]] = {}
    for p in real:
        if p not in mine:
            due, said = _due(p, days, tz), _said(p, quotes)
            promise = Owed(what=p.title.strip()[:200], quote=said, meeting=recording.title[:200], due_at=due)
            person = p.who.strip()[:100]
            theirs = _Owed(person, promise, _when(p, sentences), by_words(due, first, bool(_clock(p.time))))
            owed.setdefault(person.casefold(), []).append(theirs)
    return Promises(
        mine=tidy([
            _draft(n, p, _due(p, days, tz), quotes, _when(p, sentences)) for n, p in enumerate(mine, 1)
        ]),
        unclear=[p.title for p in mine if _nobody(p.who)],
        others=_messages(sarvam, user, owed),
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


def _due(p: _Promise, days: dict[str, date], tz: ZoneInfo) -> datetime | None:
    day = days.get(p.day or "")
    same_day = _clock(p.time) or "end of" in p.when.casefold()  # "before Friday noon", "before the end of Friday"
    if day and p.before and not same_day:
        day -= timedelta(days=2 if p.day == "weekend" else 1)
    return datetime.combine(day, time_of(p.time), tz) if day else None


def _said(p: _Promise, sentences: list[tuple[str, str]]) -> str:
    return sentences[p.sentence - 1][1][:500] if 1 <= p.sentence <= len(sentences) else ""


def _when(p: _Promise, sentences: list[tuple[str, str]]) -> str:
    """Only words that really are in the meeting: people check the date against them."""
    words = " ".join(p.when.split()).strip(" .,;!?।\"“”")
    return words[:100] if any(words.casefold() in said.casefold() for _, said in sentences) else ""


def _draft(n: int, m: _Promise, due: datetime | None, sentences: list[tuple[str, str]], words: str) -> TaskDraft:
    said = _said(m, sentences)
    return TaskDraft(
        ref=str(n), title=m.title.strip()[:200], category="Work",
        description=f"From the meeting: “{said}”" if said else "",
        priority=m.priority, estimated_minutes=max(5, min(240, round(m.minutes / 5) * 5)),
        deadline=due, due_words=words,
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
    return _clock(text) or END_OF_DAY


def _clock(text: str | None) -> time | None:
    try:
        return time.fromisoformat(text or "").replace(tzinfo=None)
    except ValueError:
        return None


def _messages(sarvam: SarvamService, user: User, owed: dict[str, list[_Owed]]) -> list[Reminder]:
    """One message for each person who promised something, and none to a "Speaker 2" whom nobody could look up. Each one
    is written from that person's promises alone: when the model saw them all, it mixed them up (measured)."""
    people = [theirs for name, theirs in owed.items() if not name.startswith("speaker")][:5]

    def write(theirs: list[_Owed]) -> Reminder:
        person, by = theirs[0].person, [o.by for o in theirs]
        message = write_message(sarvam, user, person, [(o.promise.what, o.by) for o in theirs])
        return Reminder(
            person=person, message=message, promises=[o.promise for o in theirs],
            due_words=[o.due_words for o in theirs], by=by,
        )

    with ThreadPoolExecutor(5) as pool:
        return [*pool.map(write, people)]


def write_message(sarvam: SarvamService, user: User, person: str, promised: list[tuple[str, str]]) -> str:
    """From what `person` promised, and by when in words."""
    about = {
        "from": user.full_name, "to": person,
        "promised": [{"what": _inside(what)} | ({"by": by} if by else {}) for what, by in promised],
    }
    prompt = THANKS_PROMPT.format(language=LANGUAGES.get(user.preferences.language, "English"))
    messages = [
        {"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
    ]
    try:
        message = sarvam.chat(messages, max_tokens=1200, reason=False).text.strip()
    except AIUnavailable:
        message = ""
    if not message or blanks(message):  # a plain list is better than losing the promise
        lines = [f"- {what}" + (f", by {by}" if by else "") for what, by in promised]
        message = "\n".join([f"Hi {person}, thank you for the meeting. This is what you said you would do:", *lines])
    return message[:2000].strip()


def _inside(title: str) -> str:
    """ "Fix the page" as it is written inside a sentence, but "PDF" stays "PDF"."""
    return title[:1].lower() + title[1:] if title[1:2].islower() or title[1:2] == " " else title


def by_words(due: datetime | None, today: date, with_time: bool) -> str:
    """A deadline as a message says it. The weekday alone is enough for the coming week."""
    if due is None:
        return ""
    day = f"{due:%A}" if (due.date() - today).days < 7 else f"{due:%A}, {due.day} {due:%B}"
    return f"{day} at {due:%H:%M}" if with_time else day


def days_needed(drafts: list[TaskDraft], user: User) -> int:
    """Up to the last deadline, but at least two days and at most a week."""
    tz = zone(user)
    today = utcnow().astimezone(tz).date()
    due = [d.deadline.astimezone(tz).date() for d in drafts if d.deadline]
    last = max(due, default=today + timedelta(days=2))
    return max(2, min(7, (last - today).days + 1))
