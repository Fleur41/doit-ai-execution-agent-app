"""Tasks that come back."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.clock import utcnow
from app.models import Reminder, User
from app.services.notifications.service import NotificationService
from app.services.planner.engine import Item, spread
from app.services.tasks.repeat import clean, following, settle
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, send

T = "/api/v1/tasks"
INDIA, BERLIN = ZoneInfo("Asia/Kolkata"), ZoneInfo("Europe/Berlin")


def at(day, hour=17, tz=INDIA):
    return datetime.combine(date.fromisoformat(day), time(hour), tz)


@pytest.mark.parametrize(("written", "kept"), [
    ("daily", "daily"), ("Weekdays", "mon,tue,wed,thu,fri"), ("weekends", "sat,sun"), ("Thursday, mon", "mon,thu"),
    (["tue", "tue"], "tue"), ("mon,tue,wed,thu,fri,sat,sun", "daily"), ("monthly:07", "monthly:7"),
    ("", None), (None, None), ("null", None), ("Once", None),
    ("every 2 weeks", "weeks:2"), ("biweekly", "weeks:2"), ("weeks:3", "weeks:3"), ("every 1 week", "weekly"),
])
def test_one_way_to_write_each_rule(written, kept):
    assert clean(written) == kept


@pytest.mark.parametrize("bad", ["hourly", "monthly:32", "monthly:0", "weeks:0", "weeks:13", "mon;tue", "mon,x", ","])
def test_other_rules_are_refused(client, bad):
    with pytest.raises(ValueError):
        clean(bad)
    assert client.post(T, json={"title": "x", "repeat": bad}).status_code == 422


@pytest.mark.parametrize(("rule", "due", "now", "next_day"), [
    ("daily", "2027-01-01", "2027-01-01", "2027-01-02"),
    ("daily", "2027-01-01", "2027-01-20", "2027-01-20"),  # after a holiday only one is waiting
    ("mon,thu", "2027-01-04", "2027-01-04", "2027-01-07"),
    ("mon,thu", "2027-01-07", "2027-01-05", "2027-01-11"),  # finished early
    ("tue", "2027-01-06", "2027-01-06", "2027-01-12"),  # moved to a Wednesday once
    ("weeks:2", "2027-01-01", "2027-01-01", "2027-01-15"),
    ("weeks:2", "2027-01-01", "2027-01-20", "2027-01-29"),  # not the 22nd, which is the week between
    ("weeks:3", "2027-01-15", "2027-01-10", "2027-02-05"),
    ("monthly:31", "2027-01-31", "2027-01-31", "2027-02-28"),
    ("monthly:31", "2027-02-28", "2027-02-28", "2027-03-31"),
    ("monthly:29", "2028-01-29", "2028-02-01", "2028-02-29"),
    ("monthly:5", "2026-12-05", "2026-12-28", "2027-01-05"),
])
def test_the_next_day(rule, due, now, next_day):
    assert following(rule, at(due), at(now, 9), INDIA) == at(next_day)


def test_the_time_stays_the_same_when_the_clock_changes():
    assert following("daily", at("2027-03-27", 8, BERLIN), at("2027-03-27", 9, BERLIN), BERLIN) == datetime(
        2027, 3, 28, 6, tzinfo=UTC
    )


def test_the_first_day():
    now, six = at("2027-01-06", 12), time(18)  # a Wednesday
    assert settle("mon,thu", None, now, INDIA, six) == ("mon,thu", at("2027-01-07", 18))
    assert settle("weekly", None, now, INDIA, six) == ("wed", at("2027-01-06", 18))
    assert settle("daily", None, now, INDIA, time(9)) == ("daily", at("2027-01-07", 9))
    assert settle("monthly", at("2027-01-31"), now, INDIA, six) == ("monthly:31", at("2027-01-31"))
    assert settle("monthly:31", at("2027-02-28"), now, INDIA, six)[0] == "monthly:31"  # not moved, only shorter
    assert settle("monthly:31", at("2027-02-10"), now, INDIA, six)[0] == "monthly:10"
    assert settle("weeks:2", None, now, INDIA, time(9)) == ("weeks:2", at("2027-01-07", 9))
    assert settle("weeks:2", at("2027-01-08"), now, INDIA, six) == ("weeks:2", at("2027-01-08"))
    assert settle(None, None, now, INDIA, six) == (None, None)


def items(client, status="open"):
    return client.get(T, params={"status": status}).json()["items"]


def test_a_finished_task_comes_back_once(client, add_task):
    due = utcnow().replace(microsecond=0) + timedelta(hours=1)
    task = add_task("Water the plants", repeat="daily", deadline=due.isoformat(), steps=["Balcony"], category="Home")
    url = f"{T}/{task['id']}"
    client.patch(f"{url}/steps/{task['steps'][0]['id']}", json={"is_done": True})
    for _ in range(2):
        assert client.patch(url, json={"status": "completed"}).json()["status"] == "completed"
    [again] = items(client)
    assert (again["title"], again["repeat"], again["category"]) == ("Water the plants", "daily", "Home")
    assert datetime.fromisoformat(again["deadline"]) == due + timedelta(days=1)
    assert [s["is_done"] for s in again["steps"]] == [False] and len(items(client, "completed")) == 1

    client.patch(url, json={"status": "pending"})  # finished by mistake
    assert [t["id"] for t in items(client)] == [task["id"]]
    client.patch(url, json={"status": "completed"})
    [again] = items(client)
    client.patch(f"{T}/{again['id']}", json={"title": "Water the herbs"})
    client.patch(url, json={"status": "pending"})  # what somebody changed is kept, and it does not double
    client.patch(url, json={"status": "completed"})
    assert [t["title"] for t in items(client)] == ["Water the herbs"]


def test_it_can_stop(client, add_task):
    task = add_task("Gym", repeat="mon,thu")
    assert task["deadline"]
    assert client.patch(f"{T}/{task['id']}", json={"title": "Gym!"}).json()["repeat"] == "mon,thu"
    assert client.patch(f"{T}/{task['id']}", json={"deadline": None}).json()["deadline"]
    assert client.patch(f"{T}/{task['id']}", json={"repeat": None}).json()["repeat"] is None
    client.patch(f"{T}/{task['id']}", json={"status": "completed"})
    assert items(client) == []
    other = add_task("Run", repeat="daily")
    client.delete(f"{T}/{other['id']}")
    third = add_task("Swim", repeat="daily")
    client.patch(f"{T}/{third['id']}", json={"status": "cancelled"})
    assert items(client) == []


def test_skipping_moves_it_on(client, make_client, add_task):
    due = utcnow().replace(microsecond=0) + timedelta(hours=2)
    task = add_task("Gym", repeat="daily", deadline=due.isoformat(), estimated_minutes=30)
    planner, wanted = "/api/v1/planner", {"task_ids": [task["id"]], "available_minutes": 60}
    plan = client.post(f"{planner}/proposals", json=wanted | {"start_at": utcnow().isoformat()}).json()
    assert client.post(f"{planner}/plans/{plan['id']}/approve").json()["blocks"]
    day = plan["plan_date"]
    skipped = client.post(f"{T}/{task['id']}/skip").json()
    assert datetime.fromisoformat(skipped["deadline"]) == due + timedelta(days=1) and skipped["status"] == "pending"
    left = client.get(f"{planner}/day", params={"day": day}).json()["active"]
    assert not [b for b in left["blocks"] if b["kind"] == "task"]
    assert client.post(f"{T}/{add_task('Once')['id']}/skip").status_code == 400
    assert make_client("else@example.com").post(f"{T}/{task['id']}/skip").status_code == 404


def test_it_waits_for_its_day(client, add_task):
    task = add_task("Stretch", repeat="daily", deadline=(utcnow() + timedelta(minutes=1)).isoformat())
    client.patch(f"{T}/{task['id']}", json={"status": "completed"})
    add_task("Report", deadline=(utcnow() + timedelta(days=5)).isoformat())
    assert [t["title"] for t in client.get(f"{T}/prioritized").json()] == ["Report"]


def test_over_several_days_it_stays_on_its_own():
    windows = [(datetime(2027, 1, d, 9, tzinfo=UTC), 480) for d in (4, 5, 6)]
    morning = datetime(2027, 1, 5, tzinfo=UTC)
    bins = Item("b", "Bins", 10, "urgent", morning + timedelta(hours=18), earliest=morning)
    days = spread([bins, Item("r", "Report", 60)], windows)
    assert ["b" in [i.key for i in day] for day in days] == [False, True, False]


def test_reminders_do_not_announce_tomorrows(client, db, add_task):
    add_task("Pills", repeat="daily", deadline=(utcnow() + timedelta(hours=20)).isoformat())
    add_task("Bill", deadline=(utcnow() + timedelta(hours=20)).isoformat())
    NotificationService(db, db.query(User).one()).check_deadlines()
    db.commit()
    assert [r.title for r in db.query(Reminder)] == ["Due soon: Bill"]


def test_the_assistant_can_set_it_up(client, sarvam):
    bins = {"title": "Take out the bins", "repeat": "weekly", "deadline": "2030-01-01T18:00:00Z"}
    sarvam.replies = [tool("create_task", bins), text("Shall I add it?")]
    [card] = send(client, "Remind me to take out the bins every Tuesday at six")["executions"]
    assert card["preview"]["task"]["repeat"] == "tue"
    decide(client, card)
    [task] = items(client)
    assert task["repeat"] == "tue"
    sarvam.replies = [tool("update_task", {"task_id": task["id"], "repeat": "monthly"}), text("OK?")]
    [card] = send(client, "Make it monthly")["executions"]
    assert card["preview"]["after"] == {"repeat": "monthly:1"} and card["preview"]["before"] == {"repeat": "tue"}
    sarvam.replies = [tool("update_task", {"task_id": task["id"], "repeat": "once"}), text("OK?")]
    [card] = send(client, "Stop repeating it")["executions"]
    assert card["preview"]["after"] == {"repeat": None}
    decide(client, card)
    assert items(client)[0]["repeat"] is None
