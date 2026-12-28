from datetime import timedelta

from sqlalchemy import update

from app.core.clock import utcnow
from app.models import FocusSession
from app.tests.test_planner_focus import approve, plan_now

F = "/api/v1/focus/sessions"


def finished(client, db, ago: int = 30, **start) -> dict:
    """A session that ran and ended `ago` seconds ago."""
    s = client.post(F, json=start).json()
    client.post(f"{F}/{s['id']}/finish", json={})
    ended = utcnow() - timedelta(seconds=ago)
    db.execute(update(FocusSession).where(FocusSession.id == s["id"]).values(ended_at=ended))
    db.commit()
    return s


def test_every_fourth_break_is_long(client, db):
    client.patch("/api/v1/users/me/preferences", json={"break_minutes": 4, "long_break_minutes": 20})
    assert [finished(client, db)["break_minutes"] for _ in range(5)] == [4, 4, 4, 20, 4]
    assert finished(client, db, break_minutes=0)["break_minutes"] == 0  # chosen by the user


def test_break_time_is_counted_but_never_more_than_was_possible(client, db):
    s = finished(client, db, ago=120, break_minutes=5)
    assert client.post(f"{F}/{s['id']}/break", json={"seconds": 90}).json()["break_seconds"] == 90
    assert client.post(f"{F}/{s['id']}/break", json={"seconds": 3600}).json()["break_seconds"] in (120, 121, 122)
    summary = client.get("/api/v1/analytics/summary").json()
    assert summary["today"]["break_minutes"] == summary["break_minutes"] == 2


def test_no_break_while_running_and_not_for_others(client, make_client):
    s = client.post(F, json={}).json()
    assert client.post(f"{F}/{s['id']}/break", json={"seconds": 5}).json()["error"]["code"] == "focus_active"
    other = make_client("sam@example.com")
    assert other.post(f"{F}/{s['id']}/break", json={"seconds": 5}).status_code == 404
    assert other.post(f"{F}/{s['id']}/restart").status_code == 404


def test_start_over(client, db):
    s = client.post(F, json={"minutes": 25}).json()
    db.execute(update(FocusSession).values(started_at=utcnow() - timedelta(minutes=20), paused_seconds=60))
    db.commit()
    client.post(f"{F}/{s['id']}/pause")
    again = client.post(f"{F}/{s['id']}/restart").json()
    assert again["id"] == s["id"] and again["paused_at"] is None and again["paused_seconds"] == 0
    assert client.post(f"{F}/{s['id']}/finish", json={}).json()["focused_seconds"] < 5


def test_week(client, add_task):
    today = utcnow().date()
    due = add_task("Pay rent", deadline=f"{today + timedelta(days=3)}T12:00:00Z", estimated_minutes=20)
    add_task("Far away", deadline=f"{today + timedelta(days=9)}T12:00:00Z")
    plan = approve(client, plan_now(client, [due["id"]]))
    # From the plan's own day, because a plan made close to midnight is for the next one.
    week = client.get(f"/api/v1/planner/week?start={plan['plan_date']}").json()
    assert len(week) == 7 and {b["title"] for b in week[0]["blocks"]} == {"Pay rent"}
    assert all(b["kind"] == "task" for d in week for b in d["blocks"])
    assert [t["title"] for d in week for t in d["due"]] == ["Pay rent"]
    assert client.get("/api/v1/planner/week?start=0001-01-01").status_code == 400


def test_week_is_ones_own(client, make_client, add_task):
    add_task(deadline=(utcnow() + timedelta(hours=1)).isoformat())
    week = make_client("sam@example.com").get(f"/api/v1/planner/week?start={utcnow().date()}").json()
    assert not any(d["due"] or d["blocks"] for d in week)
