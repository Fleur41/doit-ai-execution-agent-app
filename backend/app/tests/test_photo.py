"""Tasks from a photo: what is sent to Sarvam, and what becomes of its answer."""

import json
import uuid
from datetime import timedelta

import httpx
import pytest

from app.core.clock import utcnow
from app.tests.fakes import text
from app.tests.test_agent import decide

URL = "/api/v1/agent/photo"
JPEG = b"\xff\xd8\xff\xe0 a picture"


def seen(*tasks, goal=""):
    base = {"written": "", "mark": "none", "steps": [], "minutes": 32, "priority": "medium", "day": None, "time": None}
    return text(json.dumps({"goal": goal, "tasks": [base | t for t in tasks]}))


def send(client, data=JPEG, client_id=None, mime="image/jpeg"):
    form = {"client_id": str(client_id or uuid.uuid4())}
    return client.post(URL, files={"photo": ("p.jpg", data, mime)}, data=form)


def test_a_list_becomes_a_plan(client, sarvam):
    day = (utcnow() + timedelta(days=3)).date().isoformat()
    sarvam.replies = [seen(
        {"title": "Order the tiles", "written": "order tiles - fri!!", "priority": "high", "day": day, "time": "15:30"},
        {"title": "Paint the wall", "steps": ["white", "grey"]}, {"title": "Measure the room", "mark": "crossed_out"},
        goal="Kitchen renovation",
    )]
    reply = send(client, mime="application/pdf").json()  # the bytes decide, not the name
    [card] = reply["executions"]
    first, second = card["preview"]["tasks"]
    assert (first["title"], first["priority"], first["estimated_minutes"]) == ("Order the tiles", "high", 30)
    assert first["description"] == "From the photo: “order tiles - fri!!”" and first["deadline"].startswith(day)
    assert second["steps"] == ["white", "grey"] and second["deadline"] is None
    assert card["preview"]["project"] == "Kitchen renovation"
    assert "2 things" in reply["content"] and "1 that is already ticked off" in reply["content"]

    body = sarvam.body()
    picture, about = body["messages"][1]["content"]
    assert sarvam.requests[0].url.path == "/v2/chat/completions" and body["model"] == "gemma4"
    assert picture["image_url"]["url"].startswith("data:image/jpeg;base64,/9j/") and "calendar" in about["text"]
    assert body["response_format"]["json_schema"]["strict"] is True

    assert client.get("/api/v1/tasks").json()["total"] == 0  # nothing before approval
    decide(client, card)
    assert client.get("/api/v1/tasks").json()["total"] == 2
    assert [p["name"] for p in client.get("/api/v1/projects").json()] == ["Kitchen renovation"]
    [listed] = client.get("/api/v1/agent/conversations").json()["items"]
    assert listed["title"] == "Photo: Kitchen renovation"


def test_sending_a_photo_twice_reads_it_once(client, sarvam):
    sarvam.replies = [seen({"title": "Call Mum"})]
    once = uuid.uuid4()
    first, second = send(client, client_id=once).json(), send(client, client_id=once).json()
    assert first["id"] == second["id"] and len(sarvam.requests) == 1
    assert first["executions"][0]["preview"]["project"] == ""


def test_long_lists_lose_nothing(client, sarvam):
    sarvam.replies = [seen(
        {"title": "Buy groceries", "steps": [f"item{n}" for n in range(20)]},
        *({"title": f"Job {n}"} for n in range(13)),
    )]
    reply = send(client).json()
    tasks = reply["executions"][0]["preview"]["tasks"]
    assert len(tasks) == 12 and "Job 11; Job 12" in reply["content"]
    assert ", ".join(tasks[0]["steps"]) == ", ".join(f"item{n}" for n in range(20)) and len(tasks[0]["steps"]) <= 8


def test_odd_answers_are_repaired(client, sarvam):
    odd = {
        "title": "Pay rent", "written": "- rent $\\rightarrow$ Anna",
        "day": "soon", "time": "late", "priority": "ASAP", "minutes": 0,
    }
    past = {"title": "File taxes", "day": "2020-01-01"}
    fenced = "```json\n" + json.dumps({"tasks": [odd, past, {"title": "-"}]}) + "\n```"
    sarvam.replies = [text("I see a list."), text(fenced)]
    tasks = send(client).json()["executions"][0]["preview"]["tasks"]
    assert [(t["title"], t["deadline"], t["priority"], t["estimated_minutes"]) for t in tasks] == [
        ("Pay rent", None, "medium", 5), ("File taxes", None, "medium", 30),
    ]
    assert tasks[0]["description"] == "From the photo: “rent → Anna”"


@pytest.mark.parametrize("answer, message", [
    (seen(), "nothing to do"), (seen({"title": "Old job", "mark": "ticked"}), "already ticked off"),
])
def test_nothing_to_do(client, sarvam, answer, message):
    sarvam.replies = [answer]
    response = send(client)
    assert response.status_code == 400 and message in response.json()["error"]["message"]
    assert client.get("/api/v1/agent/conversations").json()["total"] == 0


def test_what_is_no_photo_is_refused_before_it_is_sent(client, sarvam):
    for data in (b"%PDF-1.7", b"", b"\x00\x00\x00\x18ftypheic", JPEG + b"x" * 6 * 1024 * 1024):
        assert send(client, data).status_code == 400
    assert sarvam.requests == []


@pytest.mark.parametrize("status, code", [(400, "bad_photo"), (413, "bad_photo"), (500, "ai_unavailable")])
def test_sarvam_refuses(client, sarvam, status, code):
    sarvam.replies = [httpx.Response(status, json={"error": {"message": "x"}})]
    assert send(client).json()["error"]["code"] == code


def test_unreadable_twice(client, sarvam):
    sarvam.replies = [text("no"), text("still no")]
    assert send(client).json()["error"]["code"] == "ai_unavailable"
