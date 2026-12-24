import random
from datetime import UTC, datetime, timedelta

from app.services.planner.engine import Item, build_schedule

START = datetime(2027, 1, 4, 9, tzinfo=UTC)


def at(minutes):
    return START + timedelta(minutes=minutes)


def build(items, minutes=180, **kw):
    return build_schedule(items, start=START, available_minutes=minutes, **kw)


def order(schedule):
    return list(dict.fromkeys(b.key for b in schedule.blocks if b.key))


def test_priority_and_deadline_decide_the_order():
    items = [
        Item("low", "low", 30, "low"),
        Item("high", "high", 30, "high"),
        Item("due", "due", 30, "medium", deadline=at(120)),
    ]
    assert order(build(items)) == ["due", "high", "low"]


def test_dependency_comes_first_and_inherits_urgency():
    items = [
        Item("send", "send", 15, "urgent", depends_on=frozenset({"write"})),
        Item("other", "other", 15, "high"),
        Item("write", "write", 15, "low"),
    ]
    assert order(build(items)) == ["write", "send", "other"]


def test_long_task_is_split_with_breaks():
    s = build([Item("a", "a", 60)], focus_minutes=25, break_minutes=5)
    assert [(b.kind, (b.ends_at - b.starts_at).seconds // 60) for b in s.blocks] == [
        ("task", 25), ("break", 5), ("task", 35)]


def test_what_does_not_fit_is_reported_not_hidden():
    items = [
        Item("big", "Big", 200, "urgent"), Item("next", "Next", 10, depends_on=frozenset({"big"})), Item("ok", "Ok", 30)
    ]
    s = build(items, 60)
    assert order(s) == ["ok"]
    assert {k for k, _ in s.unscheduled} == {"big", "next"}
    assert len(s.warnings) == 2


def test_cycles_do_not_hang():
    items = [Item("a", "a", 10, depends_on=frozenset({"b"})), Item("b", "b", 10, depends_on=frozenset({"a"}))]
    assert len(build(items).unscheduled) == 2


def test_late_finish_is_flagged():
    assert "after its deadline" in build([Item("a", "A", 60, deadline=at(30))]).warnings[0]


def test_invariants_hold_for_random_input():
    rng = random.Random(7)
    for _ in range(400):
        items = [
            Item(str(i), str(i), rng.randint(5, 150), rng.choice(["low", "medium", "high", "urgent"]),
                 at(rng.randint(-60, 600)) if rng.random() < 0.4 else None,
                 frozenset(str(j) for j in range(i) if rng.random() < 0.2))
            for i in range(rng.randint(1, 8))
        ]
        busy = [(at(s), at(s + rng.randint(5, 60))) for s in (rng.randint(-30, 400) for _ in range(rng.randint(0, 3)))]
        available = rng.randint(10, 480)
        s = build(items, available, busy=busy, focus_minutes=rng.choice([5, 25, 50]), break_minutes=rng.choice([0, 5]))
        for a, b in zip(s.blocks, s.blocks[1:], strict=False):
            assert a.ends_at <= b.starts_at
        for b in s.blocks:
            assert START <= b.starts_at < b.ends_at <= at(available)
            assert all(b.ends_at <= x or b.starts_at >= y for x, y in busy)
        skipped = {k for k, _ in s.unscheduled}
        for item in items:
            mine = [b for b in s.blocks if b.key == item.key]
            total = sum((b.ends_at - b.starts_at).total_seconds() / 60 for b in mine)
            assert total == (0 if item.key in skipped else item.minutes)
            for dep in item.depends_on if mine else ():
                assert max(b.ends_at for b in s.blocks if b.key == dep) <= mine[0].starts_at
