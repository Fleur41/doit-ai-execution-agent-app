import json
import uuid
from datetime import datetime, timedelta

import httpx
import pytest

from app.services.google import client as google
from app.services.google.client import join_link
from app.tests.fakes import _completion, text, tool
from app.tests.test_agent import send
from app.tests.test_everyday import tomorrow
from app.tests.test_google import G, approve, connected, fake  # noqa: F401


@pytest.fixture
def meeting(client, connected):  # noqa: F811
    ten = tomorrow(client, 10)
    connected.events = [{
        "id": "event_1", "summary": "1:1 with John", "organizer": {"self": True},
        "start": {"dateTime": ten.isoformat()}, "end": {"dateTime": (ten + timedelta(hours=2)).isoformat()},
        "attendees": [{"self": True}, {"email": "john@example.com"}], "hangoutLink": "https://meet.google.com/abc",
    }]
    return ten


def ask(client, sarvam, name, **args):
    sarvam.replies = [tool(name, args), text("Shall I?")]
    return send(client, "Change it")["executions"][0]


def changes(connected, method):  # noqa: F811
    return [r for r in connected.requests if r.method == method]


def test_move_keeps_the_length_and_tells_the_guests(client, connected, sarvam, meeting):  # noqa: F811
    card = ask(client, sarvam, "move_meeting", event_id="event_1", starts_at=(meeting + timedelta(hours=1)).isoformat())
    shown = card["preview"]
    assert (shown["title"], shown["guests"], shown["conflicts"]) == ("1:1 with John", 1, [])  # not with itself
    assert not changes(connected, "PATCH")
    assert approve(client, card)["status"] == "executed"
    [request] = changes(connected, "PATCH")
    assert str(request.url).startswith(f"{google.EVENTS}/event_1?") and request.url.params["sendUpdates"] == "all"
    body = json.loads(request.content)
    assert body["end"]["dateTime"][:13] == shown["ends_at"][:13]
    assert (meeting + timedelta(hours=3)).timestamp() == datetime.fromisoformat(
        body["end"]["dateTime"]
    ).timestamp()


def test_cancel_waits_for_approval_and_can_be_repeated(client, connected, sarvam, meeting):  # noqa: F811
    card = ask(client, sarvam, "cancel_meeting", event_id="event_1")
    assert card["destructive"] and card["summary"] == "Cancel “1:1 with John”" and not changes(connected, "DELETE")
    connected.answer = httpx.Response(410)  # somebody was faster
    assert approve(client, card)["status"] == "executed" and len(changes(connected, "DELETE")) == 1


def test_a_meeting_that_is_gone_cannot_be_moved(client, connected, sarvam, meeting):  # noqa: F811
    card = ask(client, sarvam, "move_meeting", event_id="event_1", minutes=30)
    connected.answer = httpx.Response(404)
    assert "no longer in your calendar" in approve(client, card)["error"]


def test_what_cannot_be_changed(client, connected, sarvam, meeting):  # noqa: F811
    assert "can only change" in ask(client, sarvam, "cancel_meeting", event_id="made-up")["error"]
    assert "already at that time" in ask(client, sarvam, "move_meeting", event_id="event_1")["error"]
    connected.events[0]["organizer"] = {"email": "boss@example.com"}
    assert "Only the person" in ask(client, sarvam, "move_meeting", event_id="event_1", minutes=30)["error"]
    assert ask(client, sarvam, "cancel_meeting", event_id="event_1")["summary"].startswith("Remove")


def test_the_model_gets_ids_but_the_app_gets_the_link(client, connected, sarvam, meeting):  # noqa: F811
    send(client, "Any meetings?")
    prompt = sarvam.body()["messages"][0]["content"]
    assert "event_1" in prompt and "meet.google.com" not in prompt
    [event] = client.get(f"{G}/events").json()
    assert event["link"] == "https://meet.google.com/abc" and event["mine"] is True


def test_join_links():
    zoom = "https://us02web.zoom.us/j/123?pwd=a&b=1"
    assert join_link({"location": f"Room 4, {zoom}"}) == zoom
    assert join_link({"description": '<a href="https://us02web.zoom.us/j/123?pwd=a&amp;b=1">Join</a>'}) == zoom
    entry = {"entryPointType": "video", "uri": "https://example.webex.com/meet/sam"}
    assert join_link({"conferenceData": {"entryPoints": [entry]}}) == entry["uri"]
    for harmless in ("https://zoom.us.evil.com/j/1", "https://evil.com/?x=meet.google.com/", "http://zoom.us/j/1", ""):
        assert join_link({"location": harmless}) == ""
    assert join_link({"hangoutLink": "javascript:alert(1)"}) == ""


def several(sarvam, *calls):
    asked = [
        {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        for i, (name, args) in enumerate(calls)
    ]
    answer = {"role": "assistant", "content": None, "tool_calls": asked}
    sarvam.replies = [_completion(answer, "tool_calls"), text("Ok?")]


def decide(client, approve=(), reject=()):
    ids = {"approve": [e["id"] for e in approve], "reject": [e["id"] for e in reject]}
    return client.post("/api/v1/agent/executions/decide", json=ids)


def test_several_things_with_one_confirmation(client, connected, sarvam, meeting, add_task):  # noqa: F811
    task = add_task("Old idea")
    noon = (meeting + timedelta(hours=4)).isoformat()
    several(
        sarvam,
        ("create_task", {"title": "Send Acme follow-up"}), ("plan_meeting", {"title": "Call", "starts_at": noon}),
        ("cancel_meeting", {"event_id": "event_1"}), ("delete_task", {"task_id": task["id"]}),
        ("send_text", {"to": "Mum", "message": "Hi"}),
    )
    cards = send(client, "Do all of this")["executions"]
    assert [c["group"] for c in cards] == ["add", "add", "remove", "remove", None]
    assert decide(client, cards).json()["error"]["code"] == "not_together"  # a text is sent by the user
    assert [t["title"] for t in client.get("/api/v1/tasks").json()["items"]] == ["Old idea"]

    done = decide(client, cards[:3], cards[3:4]).json()
    assert [e["status"] for e in done] == ["executed", "executed", "executed", "rejected"]
    assert len(connected.sent(google.EVENTS)) == len(changes(connected, "DELETE")) == 1
    assert client.get("/api/v1/tasks").json()["total"] == 2
    again = decide(client, cards[:3], cards[3:4]).json()
    assert [e["status"] for e in again] == [e["status"] for e in done]
    assert client.get("/api/v1/tasks").json()["total"] == 2 and len(changes(connected, "DELETE")) == 1


def test_one_that_fails_does_not_stop_the_others(client, sarvam, add_task):
    task = add_task("Old")
    several(sarvam, ("delete_task", {"task_id": task["id"]}), ("create_task", {"title": "New"}))
    cards = send(client, "Both")["executions"]
    client.delete(f"/api/v1/tasks/{task['id']}")
    assert [e["status"] for e in decide(client, cards).json()] == ["failed", "executed"]


def test_only_ones_own(client, make_client, sarvam):
    several(sarvam, ("create_task", {"title": "Mine"}))
    cards = send(client, "Add it")["executions"]
    assert decide(make_client("sam@example.com"), cards).status_code == 404
    assert decide(client, [{"id": str(uuid.uuid4())}]).status_code == 404
