"""What other people promised: kept once the message is sent, reminded about, and nudged."""

from datetime import datetime, timedelta

import pytest

from app.core.clock import utcnow
from app.models import Commitment, Reminder, User
from app.services.notifications.service import NotificationService
from app.tests.fakes import text
from app.tests.test_agent import decide, send
from app.tests.test_recordings import promise, promises, ready, speech  # noqa: F401

URL = "/api/v1/commitments"


@pytest.fixture
def card(client, sarvam, speech):  # noqa: F811
    """The message to Daniel after a meeting. Calling it again is pressing "Get it done" again."""
    rec = ready(client, sarvam, speech, started_at=(utcnow() - timedelta(days=2)).isoformat())

    def press():
        said = [promise("Fix the page", who="Daniel", day="tomorrow", sentence=1)]
        sarvam.replies = promises(*said, message="Hi Daniel")
        return client.post(f"/api/v1/recordings/{rec['id']}/follow-up").json()["executions"][0]

    return press


def test_a_promise_is_kept_once_its_message_is_sent(client, card):
    first = card()
    assert client.get(URL).json() == []
    assert decide(client, first).json()["status"] == "executed"
    decide(client, first)  # a repeated tap
    decide(client, card())  # and the same meeting again
    [owed] = client.get(URL).json()
    assert (owed["person"], owed["what"], owed["quote"]) == ("Daniel", "Fix the page", "We launch on Monday.")
    assert owed["due_at"]


def test_the_date_that_was_sent_last_counts(client, card, sarvam, db):
    decide(client, card())
    service = NotificationService(db, db.query(User).one())
    service.check_promises()
    again, later = card(), (utcnow() + timedelta(days=4)).replace(microsecond=0)
    sarvam.replies = [text("Hi Daniel, take your time")]
    client.patch(f"/api/v1/agent/executions/{again['id']}/message", json={"dates": [later.isoformat()]})
    decide(client, again)
    [owed] = client.get(URL).json()
    assert datetime.fromisoformat(owed["due_at"]) == later
    db.query(Commitment).update({"due_at": utcnow()})
    db.commit()
    service.check_promises()
    assert db.query(Reminder).filter_by(kind="promise").count() == 2  # asked again on the new date


def test_declining_the_message_keeps_nothing(client, card):
    assert decide(client, card(), "reject").status_code == 200
    assert client.get(URL).json() == []


def test_reminder_when_due_until_ticked_off(client, card, db):
    decide(client, card())
    service = NotificationService(db, db.query(User).one())
    service.check_promises()
    service.check_promises()
    assert [r.title for r in db.query(Reminder).filter_by(kind="promise")] == ["Has Daniel done it?"]
    owed = client.get(URL).json()[0]
    assert client.patch(f"{URL}/{owed['id']}", json={"done": True}).json()["done_at"]
    assert client.get(URL).json() == []


def test_nudge_is_a_suggestion(client, card, sarvam, db):
    decide(client, card())
    owed = client.get(URL).json()[0]
    sarvam.replies = [text("Hi Daniel, how is the page going?")]
    [nudge] = client.post(f"{URL}/{owed['id']}/nudge").json()["executions"]
    assert nudge["status"] == "proposed" and nudge["preview"]["message"] == "Hi Daniel, how is the page going?"
    sarvam.replies = [text("Hi [name], how is it going?")]  # unusable, so the plain message is used
    [nudge] = client.post(f"{URL}/{owed['id']}/nudge").json()["executions"]
    assert "Fix the page" in nudge["preview"]["message"]
    decide(client, nudge)
    assert db.query(Commitment).count() == 1


def test_the_assistant_knows_and_others_do_not(client, make_client, card, sarvam):
    decide(client, card())
    owed = client.get(URL).json()[0]
    sarvam.replies = [text("Daniel owes you the page.")]
    send(client, "What does Daniel owe me?")
    assert "Fix the page" in sarvam.requests[-1].content.decode()
    other = make_client("sam@example.com")
    assert other.get(URL).json() == []
    assert other.patch(f"{URL}/{owed['id']}", json={"done": True}).status_code == 404
    assert other.post(f"{URL}/{owed['id']}/nudge").status_code == 404
    assert other.delete(f"{URL}/{owed['id']}").status_code == 404
