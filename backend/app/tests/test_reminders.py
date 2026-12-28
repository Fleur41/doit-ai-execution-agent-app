from datetime import UTC, datetime, timedelta

from app.core.clock import utcnow
from app.models import Reminder, Task, User
from app.services.notifications.service import NotificationService, users_to_remind
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, send

R = "/api/v1/reminders"


def iso(**ahead) -> str:
    return (utcnow() + timedelta(**ahead)).isoformat()


def run(db) -> int:
    """What the worker does every minute."""
    db.expire_all()
    users = users_to_remind(db)
    for id_ in users:
        NotificationService(db, db.get(User, id_)).check_asked()
    return len(users)


def pass_time(db, task_id: str, **ago) -> None:
    db.get(Task, task_id).remind_at = utcnow() - timedelta(**ago)
    db.commit()


def test_reminds_once_at_the_moment(client, db, add_task):
    task = add_task("Pick up the dry cleaning", remind_at=iso(hours=2))
    assert run(db) == 0 and client.get(R).json()["total"] == 0
    pass_time(db, task["id"], seconds=5)
    assert run(db) == 1 and run(db) == 0
    [r] = client.get(R).json()["items"]
    assert (r["kind"], r["title"], r["task_id"]) == ("asked", "Pick up the dry cleaning", task["id"])


def test_a_new_time_reminds_again(client, db, add_task):
    task = add_task(remind_at=iso(hours=1))
    for minutes in (30, 10):
        pass_time(db, task["id"], minutes=minutes)
        assert run(db) == 1
    assert client.get(R).json()["total"] == 2


def test_finished_or_long_past_ones_are_not_sent(client, db, add_task):
    done, old = add_task(remind_at=iso(hours=1)), add_task(remind_at=iso(hours=1))
    client.patch(f"/api/v1/tasks/{done['id']}", json={"status": "completed"})
    pass_time(db, done["id"], minutes=1)
    pass_time(db, old["id"], days=2)
    assert run(db) == 0


def test_an_asked_reminder_arrives_with_reminders_switched_off(client, db, add_task):
    client.patch("/api/v1/users/me/preferences", json={"reminders_enabled": False, "max_daily_reminders": 0})
    pass_time(db, add_task(remind_at=iso(hours=1))["id"], minutes=1)
    assert run(db) == 1 and client.get(R).json()["total"] == 1


def test_can_be_cleared(client, add_task):
    task = add_task(remind_at=iso(hours=1))
    assert client.patch(f"/api/v1/tasks/{task['id']}", json={"remind_at": None}).json()["remind_at"] is None


def test_repeating_keeps_its_distance_to_the_deadline(client, add_task):
    due = (utcnow() + timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
    task = add_task(repeat="daily", deadline=due.isoformat(), remind_at=(due - timedelta(hours=3)).isoformat())
    client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
    [copy] = client.get("/api/v1/tasks?status=open").json()["items"]
    gap = datetime.fromisoformat(copy["deadline"]) - datetime.fromisoformat(copy["remind_at"])
    assert gap == timedelta(hours=3) and copy["deadline"] > task["deadline"]
    skipped = client.post(f"/api/v1/tasks/{copy['id']}/skip").json()
    assert datetime.fromisoformat(skipped["remind_at"]) > datetime.fromisoformat(copy["remind_at"])


def test_a_repeating_reminder_without_deadline_uses_its_time(add_task):
    at = (utcnow() + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    task = add_task("Take the pills", repeat="daily", remind_at=at.isoformat())
    assert task["deadline"] == task["remind_at"]
    assert add_task(remind_at=at.isoformat())["deadline"] is None


def test_snooze_hides_it_and_brings_it_back(client, db, add_task):
    pass_time(db, add_task(remind_at=iso(hours=1))["id"], minutes=1)
    run(db)
    [r] = client.get(R).json()["items"]
    assert client.post(f"{R}/{r['id']}/snooze", json={"until": iso(minutes=10)}).status_code == 204
    assert client.get(R).json() | {"items": 0} == {"items": 0, "total": 0, "unread": 0, "limit": 20, "offset": 0}
    assert run(db) == 0
    db.get(Reminder, r["id"]).snoozed_until = utcnow() - timedelta(seconds=1)
    db.commit()
    assert run(db) == 1 and run(db) == 0
    back = client.get(R).json()
    assert back["unread"] == 1 and back["items"][0]["created_at"] > r["created_at"]


def test_snooze_only_ahead(client, db, add_task):
    pass_time(db, add_task(remind_at=iso(hours=1))["id"], minutes=1)
    run(db)
    [r] = client.get(R).json()["items"]
    for until in (iso(minutes=-1), iso(days=40)):
        assert client.post(f"{R}/{r['id']}/snooze", json={"until": until}).status_code == 400


def test_a_removed_reminder_does_not_come_back(client, db, add_task, make_client):
    add_task(deadline=iso(hours=1))
    service = NotificationService(db, db.query(User).one())
    service.check_deadlines()
    [r] = client.get(R).json()["items"]
    assert make_client("other@example.com").delete(f"{R}/{r['id']}").status_code == 404
    assert client.delete(f"{R}/{r['id']}").status_code == 204
    service.check_deadlines()
    assert client.get(R).json()["total"] == 0
    assert client.delete(f"{R}/{r['id']}").status_code == 404


def test_the_assistant_sets_one(client, sarvam):
    at = (utcnow() + timedelta(hours=3)).replace(microsecond=0)
    args = {"title": "Pick up the dry cleaning", "remind_at": at.isoformat()}
    sarvam.replies = [tool("create_task", args), text("Ok?")]
    [card] = send(client, "Remind me to pick up the dry cleaning in three hours")["executions"]
    assert card["preview"]["task"]["deadline"] is None
    decide(client, card)
    [task] = client.get("/api/v1/tasks").json()["items"]
    assert datetime.fromisoformat(task["remind_at"]).astimezone(UTC) == at


def test_the_assistant_cannot_set_one_in_the_past(client, sarvam):
    sarvam.replies = [tool("create_task", {"title": "Call", "remind_at": iso(hours=-1)}), text("When?")]
    [card] = send(client, "Remind me an hour ago")["executions"]
    assert card["status"] == "failed" and "passed" in card["error"]
