"""Plans over several days."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.clock import utcnow
from app.models import DailyPlan, ScheduledTask, User
from app.services.planner.engine import Item, spread
from app.services.planner.service import PlannerService
from app.tests.fakes import plan, text, tool
from app.tests.test_agent import decide, send

START = datetime(2027, 1, 4, 9, tzinfo=UTC)
WINDOWS = [(START + timedelta(days=n), 480) for n in range(3)]


def keys(days):
    return [[i.key for i in day] for day in days]


def test_work_is_shared_out_fairly():
    assert keys(spread([Item(k, k, 60) for k in "abcdef"], WINDOWS)) == [["a", "b"], ["c", "d"], ["e", "f"]]
    assert keys(spread([Item(k, k, 60) for k in "abc"], WINDOWS)) == [["a"], ["b"], ["c"]]


def test_a_short_first_day_gets_less():
    windows = [(START, 60), *WINDOWS[1:]]
    first, *rest = keys(spread([Item(k, k, 60) for k in "abcdefgh"], windows))
    assert len(first) < min(map(len, rest))


def test_deadlines_and_what_they_need_come_first():
    items = [Item(k, k, 60, "urgent") for k in "abcd"] + [
        Item("need", "need", 60, "low"),
        Item("due", "due", 60, "low", START + timedelta(hours=8), frozenset({"need"})),
    ]
    first = keys(spread(items, WINDOWS))[0]
    assert first.index("need") < first.index("due")


def _planned(db, client):
    db.expire_all()
    rows = db.query(ScheduledTask, DailyPlan).join(DailyPlan).filter(DailyPlan.status == "active")
    found: dict[date, list[str]] = {}
    for block, day in rows:
        if block.kind == "task":
            found.setdefault(day.plan_date, []).append(block.title)
    return found


def test_existing_tasks_over_three_days(client, sarvam, add_task, db):
    for n in range(6):
        add_task(title=f"Task {n}", estimated_minutes=60)
    sarvam.replies = [tool("plan_days", {"days": 3}), text("Ready.")]
    [ex] = send(client, "Plan my work for the next 3 days")["executions"]
    assert ex["preview"]["type"] == "days" and _planned(db, client) == {}
    zone = ZoneInfo(client.get("/api/v1/users/me").json()["preferences"]["timezone"])
    shown = {datetime.fromisoformat(b["starts_at"]).astimezone(zone).date() for b in ex["preview"]["blocks"]}
    done = decide(client, ex).json()
    assert done["status"] == "executed", done
    planned = _planned(db, client)
    assert set(planned) == shown and len(planned) == 3
    saved = []
    for day in sorted(planned):
        saved += client.get(f"/api/v1/planner/day?day={day}").json()["active"]["blocks"]
    fields = ("title", "starts_at", "ends_at")  # what was approved is what is planned
    assert [[b[f] for f in fields] for b in saved] == [[b[f] for f in fields] for b in ex["preview"]["blocks"]]
    assert sorted({t for day in planned.values() for t in day}) == [f"Task {n}" for n in range(6)]
    for day in planned:  # what the planner shows when that day is opened
        assert client.get(f"/api/v1/planner/day?day={day}").json()["active"]["blocks"]
    assert done["result"]["plan"]["plan_date"] == min(planned).isoformat()


def test_tasks_leave_the_day_they_were_on(client, sarvam, add_task, db):
    for n in range(3):
        add_task(title=f"Task {n}", estimated_minutes=60)
    start = (utcnow() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    body = {"start_at": start.isoformat(), "available_minutes": 300}
    made = client.post("/api/v1/planner/proposals", json=body).json()
    assert client.post(f"/api/v1/planner/plans/{made['id']}/approve").status_code == 200
    first = (start + timedelta(days=1)).date().isoformat()
    sarvam.replies = [tool("plan_days", {"days": 3, "first_day": first}), text("Ready.")]
    [ex] = send(client, "Spread that over three days")["executions"]
    assert decide(client, ex).json()["status"] == "executed"
    titles = [t for day in _planned(db, client).values() for t in day]
    assert len(set(titles)) == 3
    assert start.date() not in _planned(db, client)


def test_new_goals_over_several_days(client, sarvam, db):
    drafts = [{"ref": f"t{n}", "title": f"Study part {n}", "estimated_minutes": 60} for n in range(3)]
    drafts[2]["depends_on"] = ["t0"]
    args = {"request": "Study for my exam over the next 3 days", "days": 3}
    sarvam.replies = [tool("plan_goals", args), plan(*drafts), text("Ready.")]
    [ex] = send(client)["executions"]
    assert ex["summary"] == "Create 3 tasks and spread them over 3 days"
    edited = client.patch(
        f"/api/v1/agent/executions/{ex['id']}",
        json={"tasks": ex["preview"]["tasks"], "available_minutes": 120},
    ).json()
    assert edited["preview"]["days"] == 3 and not edited["preview"]["unscheduled"]
    assert decide(client, ex).json()["status"] == "executed"
    planned = _planned(db, client)
    assert [planned[d][0] for d in sorted(planned)] == ["Study part 0", "Study part 1", "Study part 2"]


def test_nothing_to_plan_is_asked_about(client, sarvam):
    sarvam.replies = [tool("plan_days", {"days": 3}), text("What do you want to get done?")]
    [ex] = send(client, "Plan my work for the next 3 days")["executions"]
    assert ex["status"] == "failed" and ex["preview"] is None


@pytest.mark.parametrize(("clock", "days_ahead"), [(time(10), 0), (time(17, 20), 1), (time(22), 1)])
def test_first_day(client, db, monkeypatch, clock, days_ahead):
    user = db.query(User).one()
    zone = ZoneInfo(user.preferences.timezone)
    now = datetime.combine(date(2027, 1, 4), clock, zone)
    for module in ("app.services.planner.service", "app.core.clock"):
        monkeypatch.setattr(f"{module}.utcnow", lambda: now.astimezone(UTC))
    windows = PlannerService(db, user).windows(3)
    assert [w[0].astimezone(zone).date() for w in windows] == [
        date(2027, 1, 4) + timedelta(days=days_ahead + n) for n in range(3)
    ]
