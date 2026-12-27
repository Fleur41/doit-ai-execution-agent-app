"""Deterministic scheduling. Pure functions: no database, no clock, no network."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

PRIORITY_WEIGHT = {"urgent": 40, "high": 30, "medium": 20, "low": 10}
MIN_CHUNK = 10  # do not leave slivers of work shorter than this


@dataclass(frozen=True)
class Item:
    key: str
    title: str
    minutes: int
    priority: str = "medium"
    deadline: datetime | None = None
    depends_on: frozenset[str] = frozenset()
    earliest: datetime | None = None  # a repeating task belongs to its own day


@dataclass(frozen=True)
class Block:
    kind: str  # "task" | "break"
    key: str | None
    title: str
    starts_at: datetime
    ends_at: datetime


@dataclass
class Schedule:
    blocks: list[Block] = field(default_factory=list)
    unscheduled: list[tuple[str, str]] = field(default_factory=list)  # (key, reason)
    warnings: list[str] = field(default_factory=list)


def own_score(item: Item, now: datetime) -> int:
    score = PRIORITY_WEIGHT[item.priority]
    if item.deadline:
        hours = (item.deadline - now).total_seconds() / 3600
        score += 35 if hours <= 0 else 30 if hours <= 4 else 20 if hours <= 24 else 10 if hours <= 72 else 0
    return score


def effective_scores(items: Sequence[Item], now: datetime) -> dict[str, int]:
    """A task is at least as urgent as anything that is waiting for it."""
    scores = {i.key: own_score(i, now) for i in items}
    for _ in items:
        changed = False
        for item in items:
            for dep in item.depends_on:
                if dep in scores and scores[dep] < scores[item.key]:
                    scores[dep], changed = scores[item.key], True
        if not changed:
            break
    return scores


def order_items(items: Sequence[Item], now: datetime) -> tuple[list[Item], list[Item]]:
    """Return (ordered, blocked). Blocked items sit in a cycle or wait on something outside the list."""
    scores = effective_scores(items, now)
    far = datetime.max.replace(tzinfo=now.tzinfo)
    pending, done, ordered = list(items), set[str](), []
    while ready := [i for i in pending if i.depends_on <= done]:
        best = min(ready, key=lambda i: (-scores[i.key], i.deadline or far, i.minutes))
        ordered.append(best)
        done.add(best.key)
        pending.remove(best)
    return ordered, pending


def free_slots(
    start: datetime, end: datetime, busy: Sequence[tuple[datetime, datetime]]
) -> list[tuple[datetime, datetime]]:
    slots, cursor = [], start
    for b_start, b_end in sorted(busy):
        if b_end <= cursor or b_start >= end:
            continue
        if b_start > cursor:
            slots.append((cursor, b_start))
        cursor = max(cursor, b_end)
    if cursor < end:
        slots.append((cursor, end))
    return slots


def spread(items: Sequence[Item], windows: Sequence[tuple[datetime, int]]) -> list[list[Item]]:
    """Share items out over several days, so that each day gets a fair part of the work.

    Order is kept, so a task never lands before one it depends on. Deadlines pull a task, and what it needs, forward."""
    ordered, _ = order_items(items, windows[0][0])
    total, room = sum(i.minutes for i in ordered) or 1, sum(m for _, m in windows)
    day: dict[str, int] = {}
    done, today, limit = 0, 0, windows[0][1] / room
    for item in ordered:
        # A task belongs to the day in which its middle falls.
        while today < len(windows) - 1 and (done + item.minutes / 2) / total > limit:
            today += 1
            limit += windows[today][1] / room
        day[item.key] = today
        done += item.minutes
    for item in reversed(ordered):
        if item.deadline:
            need = timedelta(minutes=item.minutes)
            in_time = [i for i, (start, _) in enumerate(windows) if start + need <= item.deadline]
            day[item.key] = min(day[item.key], in_time[-1] if in_time else 0)
        if item.earliest:
            its_own = [i for i, (start, _) in enumerate(windows) if start >= item.earliest]
            day[item.key] = max(day[item.key], its_own[0] if its_own else 0)
        for ref in item.depends_on & day.keys():
            day[ref] = min(day[ref], day[item.key])
    return [[i for i in ordered if day[i.key] == n] for n in range(len(windows))]


def _place(
    item: Item, slots: list[tuple[datetime, datetime]], streak: int, focus: int, rest: int
) -> tuple[list[Block], list[tuple[datetime, datetime]], int] | None:
    """Try to fit the whole item. Returns new blocks, the slots left over and the unbroken work streak."""
    blocks: list[Block] = []
    left, slots = item.minutes, list(slots)
    while left > 0:
        if not slots:
            return None
        cursor, slot_end = slots[0]
        # A short remainder is absorbed instead of becoming its own block.
        chunk = left if left <= focus + MIN_CHUNK else focus
        pause = rest if streak and rest and streak + chunk > focus + MIN_CHUNK else 0
        room = int((slot_end - cursor).total_seconds() // 60) - pause
        if room < min(chunk, MIN_CHUNK):
            slots.pop(0)
            streak = 0  # the commitment in between interrupts the streak
            continue
        chunk = min(chunk, room)
        if 0 < left - chunk < MIN_CHUNK and chunk - MIN_CHUNK >= MIN_CHUNK:
            chunk = left - MIN_CHUNK
        if pause:
            blocks.append(Block("break", None, "Break", cursor, cursor + timedelta(minutes=pause)))
            cursor += timedelta(minutes=pause)
            streak = 0
        end = cursor + timedelta(minutes=chunk)
        blocks.append(Block("task", item.key, item.title, cursor, end))
        streak += chunk
        left -= chunk
        if end < slot_end:
            slots[0] = (end, slot_end)
        else:
            slots.pop(0)
            streak = 0
    return blocks, slots, streak


def build_schedule(
    items: Sequence[Item],
    *,
    start: datetime,
    available_minutes: int,
    focus_minutes: int = 25,
    break_minutes: int = 5,
    busy: Sequence[tuple[datetime, datetime]] = (),
) -> Schedule:
    result = Schedule()
    slots = free_slots(start, start + timedelta(minutes=available_minutes), busy)
    ordered, blocked = order_items(items, start)
    streak, placed = 0, set[str]()

    for item in ordered:
        if not item.depends_on <= placed:
            result.unscheduled.append((item.key, "waits on a task that did not fit"))
            continue
        fit = _place(item, slots, streak, focus_minutes, break_minutes)
        if fit is None:
            result.unscheduled.append((item.key, "not enough time"))
            continue
        blocks, slots, streak = fit
        result.blocks += blocks
        placed.add(item.key)
        if item.deadline and blocks[-1].ends_at > item.deadline:
            result.warnings.append(f"“{item.title}” finishes after its deadline.")

    result.unscheduled += [(i.key, "waits on a task outside this plan") for i in blocked]
    titles = {i.key: i.title for i in items}
    result.warnings += [f"“{titles[key]}” was left out: {why}." for key, why in result.unscheduled]
    return result
