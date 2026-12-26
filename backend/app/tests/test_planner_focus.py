import uuid
from datetime import timedelta

from sqlalchemy import update

from app.core.clock import utcnow
from app.models import DailyPlan, FocusSession, ProductivityMetric, Reminder, ScheduledTask, User
from app.services.notifications.service import NotificationService
from app.workers.jobs import accountability, watch_schedules

P = "/api/v1/planner"


def plan_now(client, ids=None, minutes=120):
    body = {"task_ids": ids, "available_minutes": minutes, "start_at": utcnow().isoformat()}
    res = client.post(f"{P}/proposals", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def approve(client, plan):
    res = client.post(f"{P}/plans/{plan['id']}/approve")
    assert res.status_code == 200, res.text
    return res.json()


def day_of(client, plan):
    return client.get(f"{P}/day?day={plan['plan_date']}").json()


def shift(db, hours):
    """Move the schedule into the past, as if time had gone by."""
    delta = timedelta(hours=hours)
    db.execute(update(ScheduledTask).values(
        starts_at=ScheduledTask.starts_at - delta, ends_at=ScheduledTask.ends_at - delta))
    db.commit()


def test_proposal_changes_nothing_until_approved(client, add_task):
    add_task()
    proposal = plan_now(client)
    day = day_of(client, proposal)
    assert day["active"] is None and day["proposal"]["id"] == proposal["id"]
    approve(client, proposal)
    assert approve(client, proposal)["status"] == "active"  # idempotent
    assert day_of(client, proposal)["active"]["id"] == proposal["id"]


def test_new_plan_keeps_existing_commitments(client, add_task):
    first = approve(client, plan_now(client, [add_task("First")["id"]]))
    second = approve(client, plan_now(client, [add_task("Second")["id"]]))
    old = [(b["title"], b["starts_at"]) for b in first["blocks"] if b["kind"] == "task"]
    new = [(b["title"], b["starts_at"]) for b in second["blocks"] if b["kind"] == "task"]
    assert set(old) <= set(new) and "Second" in {t for t, _ in new}


def test_stale_proposal_cannot_overwrite_a_newer_plan(client, add_task, db):
    old = plan_now(client, [add_task("A")["id"]])
    db.execute(update(DailyPlan).values(status="proposed"))
    db.commit()
    approve(client, plan_now(client, [add_task("B")["id"]]))
    db.execute(update(DailyPlan).where(DailyPlan.id == old["id"]).values(status="proposed"))
    db.commit()
    assert client.post(f"{P}/plans/{old['id']}/approve").json()["error"]["code"] == "plan_stale"


def test_missed_task_is_detected_and_recovered(client, add_task, db):
    task = add_task("Practise interview")
    plan = approve(client, plan_now(client))
    assert client.post(f"{P}/recover", json={}).json()["error"]["code"] == "nothing_missed"
    shift(db, 3)
    day = day_of(client, plan)
    assert [b["title"] for b in day["missed"]] == ["Practise interview"] * len(day["missed"]) and day["missed"]
    proposal = client.post(f"{P}/recover", json={"available_minutes": 60}).json()
    assert "Practise interview" in proposal["reason"]
    assert day_of(client, plan)["active"]["id"] == plan["id"]  # still untouched
    approve(client, proposal)
    assert day_of(client, plan)["missed"] == []
    client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
    assert client.get("/api/v1/analytics/summary").json()["today"]["tasks_completed"] == 1


def test_user_can_skip_a_block(client, add_task):
    add_task()
    plan = approve(client, plan_now(client))
    block = next(b for b in plan["blocks"] if b["kind"] == "task")
    assert client.post(f"{P}/blocks/{block['id']}/missed").status_code == 204
    assert day_of(client, plan)["missed"]
    recovered = client.post(f"{P}/recover", json={"available_minutes": 120}).json()
    blocks = recovered["blocks"]
    assert {b["status"] for b in blocks} == {"scheduled"}  # the skipped future slot is gone
    assert all(a["ends_at"] <= b["starts_at"] for a, b in zip(blocks, blocks[1:], strict=False))


def test_focus_session_lifecycle(client, add_task, db):
    task = add_task(estimated_minutes=25)
    approve(client, plan_now(client))
    s = client.post("/api/v1/focus/sessions", json={"task_id": task["id"], "minutes": 25}).json()
    assert client.post("/api/v1/focus/sessions", json={}).json()["error"]["code"] == "focus_active"
    url = f"/api/v1/focus/sessions/{s['id']}"
    assert client.post(f"{url}/pause").json()["paused_at"]
    assert client.post(f"{url}/resume").json()["paused_at"] is None
    assert len(client.post(f"{url}/interruptions", json={"reason": "Phone"}).json()["interruptions"]) == 1
    db.execute(update(FocusSession).values(started_at=utcnow() - timedelta(hours=5)))
    db.commit()
    done = client.post(f"{url}/finish", json={"complete_task": True}).json()
    assert done["focused_seconds"] == 25 * 60  # capped at the planned length
    assert client.post(f"{url}/finish", json={"abandon": True}).json()["status"] == "completed"
    assert client.get("/api/v1/focus/active").json() is None
    assert client.get(f"/api/v1/tasks/{task['id']}").json()["status"] == "completed"
    summary = client.get("/api/v1/analytics/summary?days=2").json()
    assert (summary["focus_minutes"], summary["interruptions"], summary["streak_days"] >= 1) == (25, 1, True)
    assert sum(h["focus_minutes"] for h in summary["hours"]) == 25


def test_analytics_are_empty_for_a_new_user(client):
    s = client.get("/api/v1/analytics/summary").json()
    assert (s["tasks_completed"], s["completion_rate"], s["streak_days"], len(s["trend"])) == (0, None, 0, 7)


def test_progress_is_compared_with_the_period_before(client, db):
    user_id = uuid.UUID(client.get("/api/v1/users/me").json()["id"])
    today = utcnow().date()
    for days_ago, planned, completed in ((2, 4, 3), (3, 4, 4), (8, 5, 1), (9, 5, 2), (20, 9, 9)):
        day = today - timedelta(days=days_ago)
        db.add(ProductivityMetric(user_id=user_id, day=day, tasks_planned=planned, tasks_completed=completed))
    db.commit()
    week = client.get("/api/v1/analytics/summary?days=7").json()
    assert (week["completion_rate"], week["previous_completion_rate"]) == (0.875, 0.3)
    assert client.get("/api/v1/analytics/summary?days=30").json()["previous_completion_rate"] is None


def test_jobs_send_each_reminder_once(client, add_task, db):
    add_task("Pay rent", deadline=(utcnow() + timedelta(hours=1)).isoformat())
    approve(client, plan_now(client))
    shift(db, 3)
    for _ in range(3):
        watch_schedules()
        accountability()
    kinds = [r["kind"] for r in client.get("/api/v1/reminders").json()["items"]]
    assert kinds.count("deadline") == 1 and kinds.count("recovery") == 1
    assert client.post("/api/v1/reminders/read").status_code == 204
    assert client.get("/api/v1/reminders").json()["unread"] == 0


def test_forgotten_focus_session_is_closed(client, db):
    client.post("/api/v1/focus/sessions", json={"minutes": 25})
    watch_schedules()
    assert client.get("/api/v1/focus/active").json()
    db.execute(update(FocusSession).values(started_at=utcnow() - timedelta(hours=3)))
    db.commit()
    watch_schedules()
    assert client.get("/api/v1/focus/active").json() is None


def test_reminder_cap_and_opt_out(client, db):
    service = NotificationService(db, db.query(User).one())
    client.patch("/api/v1/users/me/preferences", json={"max_daily_reminders": 2})
    db.expire_all()
    assert [service.send("upcoming", f"k{i}", "t") for i in range(4)] == [True, True, False, False]
    assert service.send("deadline", "d", "t") is True  # deadlines are never capped
    client.patch("/api/v1/users/me/preferences", json={"reminders_enabled": False})
    db.expire_all()
    assert service.send("deadline", "d2", "t") is False
    assert db.query(Reminder).count() == 3


def test_calendar_marks_days_with_plans_and_deadlines(make_client):
    client = make_client("cal@example.com", "Africa/Nairobi")

    def add(title, **fields):
        return client.post("/api/v1/tasks", json={"title": title, **fields}).json()

    # Half past ten in the evening in UTC is already the next day in Nairobi.
    add("Report", deadline="2027-03-10T22:30:00Z")
    done = add("Finished", deadline="2027-03-12T09:00:00Z")
    client.patch(f"/api/v1/tasks/{done['id']}", json={"status": "completed"})
    march = f"{P}/days?start=2027-03-01&end=2027-03-31"
    assert client.get(march).json() == [{"day": "2027-03-11", "planned": 0, "due": 1}]

    proposal = plan_now(client)
    day = proposal["plan_date"]
    here = f"{P}/days?start={day}&end={day}"
    assert client.get(here).json() == []  # a suggestion is not a plan yet
    approve(client, proposal)
    assert client.get(here).json() == [{"day": day, "planned": 1, "due": 0}]
    assert make_client("other@example.com").get(march).json() == []
    assert client.get(f"{P}/days?start=2027-01-01&end=2027-12-31").status_code == 400
