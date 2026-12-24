"""Texts, emails and meetings: proposed by the agent, carried out on the user's phone after approval."""

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.clock import utcnow
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, plan_goals, send
from app.tests.test_do_work import EMAIL


def event(start: datetime, minutes: int = 60, title: str = "Stand-up", **extra) -> dict:
    end = start + timedelta(minutes=minutes)
    return {"title": title, "starts_at": start.isoformat(), "ends_at": end.isoformat(), **extra}


def tomorrow(client, hour: int) -> datetime:
    tz = ZoneInfo(client.get("/api/v1/users/me").json()["preferences"]["timezone"])
    return (datetime.now(tz) + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)


def test_text_waits_for_approval(client, sarvam):
    sarvam.replies = [tool("send_text", {"to": "Mum", "message": "I will be late"}), text("Tap Send.")]
    [ex] = send(client, "Text Mum that I will be late")["executions"]
    assert ex["status"] == "proposed" and ex["preview"] == {"type": "text", "to": "Mum", "message": "I will be late"}
    assert decide(client, ex).json()["status"] == "executed"


def test_a_corrected_text_replaces_the_earlier_one(client, sarvam):
    sarvam.replies = [tool("send_text", {"to": "Mum", "message": "Home at eight"}), text("Tap Send.")]
    first = send(client, "Text Mum: home at eight")
    sarvam.replies = [tool("send_text", {"to": "Mum", "message": "Home at nine"}), text("Changed.")]
    second = send(client, "Nine, not eight", conversation_id=first["conversation_id"])
    assert decide(client, first["executions"][0]).status_code == 409
    assert decide(client, second["executions"][0]).json()["status"] == "executed"


def test_earlier_tool_calls_stay_in_the_history(client, sarvam):
    sarvam.replies = [tool("send_text", {"to": "Mum", "message": "Home at eight"}), text("Tap Send.")]
    first = send(client, "Text Mum: home at eight")
    send(client, "Thanks", conversation_id=first["conversation_id"])
    _, asked, called, result, said, _ = sarvam.body()["messages"]
    assert asked["role"] == "user" and said["content"] == "Tap Send."
    assert called["tool_calls"][0]["function"]["name"] == "send_text"
    assert result["tool_call_id"] == called["tool_calls"][0]["id"] and "proposed" in result["content"]


def test_text_with_blanks_goes_back_to_the_model(client, sarvam):
    sarvam.replies = [tool("send_text", {"to": "Mum", "message": "Meet at [place]"}), text("Where?")]
    [ex] = send(client, "Text Mum where we meet")["executions"]
    assert ex["status"] == "failed" and "[place]" in sarvam.body()["messages"][-1]["content"]


def test_email_uses_the_text_written_earlier(client, sarvam):
    sarvam.replies = [tool("do_work", {"request": "Email about the tap"}), text(EMAIL), text("Ready.")]
    first = send(client, "Write an email about the tap")
    sarvam.replies = [tool("send_email", {"to": "landlord@example.com"}), text("Tap Send.")]
    [ex] = send(client, "Send it", conversation_id=first["conversation_id"])["executions"]
    assert ex["preview"]["subject"] == "Leaking tap" and ex["preview"]["body"].startswith("Hello")
    assert ex["preview"]["blanks"] == ["[landlord name]"]


def test_calendar_reaches_the_model_only_when_shared(client, sarvam):
    send(client, "Any meetings?", calendar=[event(utcnow() + timedelta(hours=1), title="Budget review")])
    assert "Budget review" in sarvam.body()["messages"][0]["content"]
    send(client, "Any meetings?")
    assert '"calendar": null' in sarvam.body()["messages"][0]["content"]


def test_free_time_skips_meetings(client, sarvam):
    nine = tomorrow(client, 9)
    sarvam.replies = [tool("find_free_time", {"minutes": 30, "day": nine.date().isoformat()}), text("At ten.")]
    holiday = event(nine, 1440, "Holiday", all_day=True)
    send(client, "When am I free tomorrow?", calendar=[event(nine), holiday])
    free = json.loads(sarvam.body()["messages"][-1]["content"])["free"]
    assert datetime.fromisoformat(free[0]["from"]) == nine + timedelta(hours=1)


def test_meeting_reports_conflicts(client, sarvam):
    ten = tomorrow(client, 10)
    meeting = {"title": "Budget", "starts_at": ten.isoformat(), "minutes": 30, "people": ["Sam"], "agenda": "Costs"}
    sarvam.replies = [tool("plan_meeting", meeting), text("It overlaps.")]
    [ex] = send(client, "Plan a budget meeting", calendar=[event(ten, 15)])["executions"]
    assert ex["preview"]["conflicts"] == ["Stand-up"] and ex["preview"]["people"] == ["Sam"]
    past = meeting | {"starts_at": (utcnow() - timedelta(hours=1)).isoformat()}
    sarvam.replies = [tool("plan_meeting", past), text("When?")]
    assert send(client, "Plan it for earlier")["executions"][0]["status"] == "failed"


def test_plans_leave_meetings_free(client, sarvam):
    meeting = event(utcnow() + timedelta(minutes=10), 60)
    plan_goals(sarvam, {"ref": "t1", "title": "Update CV", "estimated_minutes": 50})
    [ex] = send(client, calendar=[meeting])["executions"]
    begins, ends = (datetime.fromisoformat(meeting[k]) for k in ("starts_at", "ends_at"))

    def clear(blocks):
        times = [(datetime.fromisoformat(b["starts_at"]), datetime.fromisoformat(b["ends_at"])) for b in blocks]
        return bool(times) and all(e <= begins or s >= ends for s, e in times)

    assert clear(ex["preview"]["blocks"])
    assert clear(decide(client, ex).json()["result"]["plan"]["blocks"])  # scheduled again on approval
    again = client.post("/api/v1/planner/proposals", json={
        "available_minutes": 240, "busy": [{k: meeting[k] for k in ("starts_at", "ends_at")}],
    })
    assert clear(again.json()["blocks"])
