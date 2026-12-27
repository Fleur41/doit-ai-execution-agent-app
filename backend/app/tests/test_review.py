"""The weekly review. The clock stands on Wednesday 6 January 2027, 09:00 in Nairobi."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.models import DailyPlan, Task
from app.models.enums import PlanStatus

P = "/api/v1/planner"
NOW = datetime(2027, 1, 6, 6, tzinfo=UTC)
MODULES = ("core.clock", "services.planner.service", "services.planner.review", "services.tasks.service")


@pytest.fixture(autouse=True)
def clock(monkeypatch, client):
    client.patch("/api/v1/users/me/preferences", json={
        "timezone": "Africa/Nairobi", "work_start": "09:00", "work_end": "17:00",
    })
    for name in MODULES:
        monkeypatch.setattr(f"app.{name}.utcnow", lambda: NOW)


def review(client, **data):
    response = client.post(f"{P}/review", json=data)
    assert response.status_code == 200, response.text
    return response.json()


def on(days, hour=9):
    return (datetime(2027, 1, 6, hour - 3, tzinfo=UTC) + timedelta(days=days)).isoformat()


def times(data):
    return {b["title"]: b["starts_at"][:10] for b in reversed(data["blocks"]) if b["kind"] == "task"}


def test_an_empty_week(client):
    data = review(client)
    assert (data["start"], data["end"]) == ("2026-12-31", "2027-01-06")
    assert data["finished"] == data["slipped"] == data["blocks"] == [] and data["best_day"] is None


def test_what_was_done_and_what_slipped(client, db, add_task):
    for title, ago in (("Old", 9), ("Call the bank", 2), ("Book the hall", 1)):
        task = add_task(title)
        client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
        db.query(Task).filter_by(title=title).update({"completed_at": NOW - timedelta(days=ago)})
    db.commit()
    add_task("Taxes", deadline=on(-1))
    add_task("Later", deadline=on(20))
    data = review(client)
    assert data["finished"] == ["Book the hall", "Call the bank"]
    assert [(s["title"], s["why"]) for s in data["slipped"]] == [("Taxes", "due")]
    assert data["open"] == 2 and set(times(data)) == {"Taxes", "Later"}
    assert data["warnings"] == []  # that Taxes is late is no news
    left = review(client, leave_out=[data["slipped"][0]["id"]])
    assert set(times(left)) == {"Later"} and len(left["slipped"]) == 1
    wanted = {"days": data["days"], "task_ids": data["task_ids"]}
    assert client.post(f"{P}/week", json=wanted).status_code == 201
    assert review(client)["slipped"] == []  # it has a new time


def test_the_weekend_is_free_unless_asked(client, add_task):
    for n in range(12):
        add_task(f"T{n}", estimated_minutes=240)
    days = review(client)["days"]
    assert days == ["2027-01-06", "2027-01-07", "2027-01-08", "2027-01-11", "2027-01-12"]
    assert len(review(client, weekend=True)["days"]) == 7


def test_a_repeating_task_stays_on_its_day(client, add_task):
    add_task("Bins", repeat="mon", deadline=on(5, 12))
    add_task("Market", repeat="sat", deadline=on(3, 12))
    assert times(review(client)) == {"Bins": "2027-01-11"}
    assert times(review(client, weekend=True)) == {"Bins": "2027-01-11", "Market": "2027-01-09"}


def test_the_plan_is_what_was_shown(client, db, add_task):
    busy = [{"starts_at": on(0), "ends_at": on(0, 13)}]
    for n in range(6):
        add_task(f"T{n}", estimated_minutes=150)
    data = review(client, busy=busy)
    wanted = {"days": data["days"], "task_ids": data["task_ids"], "busy": busy}
    assert db.query(DailyPlan).count() == 0  # nothing before the yes
    plans = client.post(f"{P}/week", json=wanted)
    assert plans.status_code == 201, plans.text
    blocks = [b for p in plans.json() for b in p["blocks"]]
    assert [(b["title"], b["starts_at"]) for b in blocks] == [(b["title"], b["starts_at"]) for b in data["blocks"]]
    assert blocks[0]["starts_at"] >= "2027-01-06T10:00"

    add_task("New", estimated_minutes=30)
    again = review(client, busy=busy)
    assert again["already_planned"] == 6 and set(times(again)) == {"New"}
    assert client.post(f"{P}/week", json={"days": again["days"], "task_ids": again["task_ids"]}).status_code == 201
    kept = {
        (b.title, b.starts_at) for p in db.query(DailyPlan).filter_by(status=PlanStatus.active) for b in p.blocks
    }
    assert {(b["title"], datetime.fromisoformat(b["starts_at"])) for b in blocks if b["kind"] == "task"} <= kept


def test_other_days_and_other_peoples_tasks_are_refused(client, make_client, add_task):
    task = add_task("Mine")
    far = {"days": [str(date(2027, 3, 1))], "task_ids": [task["id"]]}
    assert client.post(f"{P}/week", json=far).status_code == 400
    other = {"days": ["2027-01-07"], "task_ids": [task["id"]]}
    assert make_client("else@example.com").post(f"{P}/week", json=other).status_code in (400, 404)
