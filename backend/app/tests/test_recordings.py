"""Recorded meetings: upload, minutes, and passing them on."""

import io
import uuid
from datetime import timedelta

import httpx
import pytest

from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.session import new_session
from app.main import app
from app.models import Recording, User
from app.services.recordings.service import GIVE_UP, RecordingService
from app.services.sarvam.client import AIUnavailable, get_sarvam
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, send

URL = "/api/v1/recordings"
SAID = "Speaker 1: We launch on Monday.\nSpeaker 2: Agreed."


@pytest.fixture
def speech(sarvam):
    """Stands in for Sarvam's long-recording service."""
    service = app.dependency_overrides[get_sarvam]()
    service.said = SAID
    service.start_transcript = lambda path: "job-" + path.rsplit(".", 1)[-1]

    def transcript(job_id):
        if isinstance(service.said, Exception):
            raise service.said
        return service.said

    service.transcript = transcript
    return service


def upload(client, client_id=None, mime="audio/aac", **fields):
    data = {"client_id": str(client_id or uuid.uuid4()), "started_at": utcnow().isoformat(), "seconds": 60} | fields
    return client.post(URL, data=data, files={"audio": ("m", io.BytesIO(b"sound"), mime)})


def work(speech, recording_id):
    with new_session() as db:
        recording = db.get(Recording, uuid.UUID(recording_id))
        RecordingService(db, db.get(User, recording.user_id), speech).advance(recording)


def ready(client, sarvam, speech, title="Launch"):
    sarvam.replies = [text("Launch, 24 December\nDecisions\n- Launch on Monday")]
    rec = upload(client, title=title).json()
    work(speech, rec["id"])
    return rec


def test_minutes_are_written(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    assert rec["status"] == "processing"
    assert "Speaker 2: Agreed." in sarvam.body()["messages"][1]["content"]
    [listed] = client.get(URL).json()
    assert listed["status"] == "ready" and "Launch on Monday" in listed["minutes"]
    assert client.get(f"{URL}/{rec['id']}").json()["transcript"] == SAID
    assert client.get("/api/v1/reminders").json()["items"][0]["title"] == "Minutes ready: Launch"


def test_a_repeated_upload_is_the_same_recording(client, speech):
    key = uuid.uuid4()
    assert upload(client, key).json()["id"] == upload(client, key).json()["id"]
    assert len(client.get(URL).json()) == 1


def test_bad_uploads(client, speech):
    assert upload(client, mime="text/html").status_code == 400
    assert upload(client, seconds=9000).status_code == 400


def test_sarvam_trouble_is_tried_again_and_then_given_up(client, sarvam, speech, db):
    rec = upload(client).json()
    speech.said = None  # still working
    work(speech, rec["id"])
    speech.said = AIUnavailable("down")
    work(speech, rec["id"])
    assert client.get(URL).json()[0]["status"] == "processing"
    db.query(Recording).update({"created_at": utcnow() - GIVE_UP - timedelta(minutes=1)})
    db.commit()
    work(speech, rec["id"])
    assert client.get(URL).json()[0]["status"] == "failed"


@pytest.mark.parametrize("said", ["", AppError("That recording could not be understood.")])
def test_useless_recordings_fail_with_a_reason(client, speech, said):
    rec = upload(client).json()
    speech.said = said
    work(speech, rec["id"])
    [failed] = client.get(URL).json()
    assert failed["status"] == "failed" and failed["error"]


def test_only_one_worker_at_a_time(client, sarvam, speech, db):
    rec = upload(client).json()
    db.query(Recording).update({"claimed_at": utcnow()})
    db.commit()
    work(speech, rec["id"])
    assert client.get(URL).json()[0]["status"] == "processing" and not sarvam.requests


def test_recordings_are_private(client, make_client, speech):
    rec = upload(client).json()
    other = make_client("sam@example.com")
    assert other.get(URL).json() == []
    assert other.get(f"{URL}/{rec['id']}").status_code == 404
    assert other.delete(f"{URL}/{rec['id']}").status_code == 404
    assert client.delete(f"{URL}/{rec['id']}").status_code == 204 and client.get(URL).json() == []


def test_agent_sends_the_minutes_to_a_group(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    args = {"app": "WhatsApp", "to": "officeworkers", "group": True, "recording_id": rec["id"]}
    sarvam.replies = [tool("read_minutes", {"recording_id": rec["id"]}), tool("send_in_app", args), text("Tap Send.")]
    _, ex = send(client, "Send the minutes to officeworkers on WhatsApp")["executions"]
    assert rec["id"] in sarvam.body(-3)["messages"][0]["content"]  # the model knows about the recording
    assert ex["preview"]["group"] is True and "Launch on Monday" in ex["preview"]["message"]
    assert decide(client, ex).json()["result"] == {"on_device": True}


def test_agent_cannot_reach_other_peoples_minutes(client, make_client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    sarvam.replies = [tool("read_minutes", {"recording_id": rec["id"]}), text("Not found.")]
    [ex] = send(make_client("sam@example.com"), "Read it")["executions"]
    assert ex["status"] == "failed"


def test_opening_an_app_and_recording(client, sarvam):
    sarvam.replies = [tool("open_app", {"app": "YouTube"}), tool("record_meeting", {"title": "Budget"}), text("Ready.")]
    opened, record = send(client, "Open YouTube and take minutes")["executions"]
    assert opened["preview"] == {"type": "open_app", "app": "YouTube"}
    assert record["preview"] == {"type": "record", "title": "Budget"}


def test_message_needs_something_to_say(client, sarvam):
    sarvam.replies = [tool("send_in_app", {"app": "WhatsApp", "to": "Kudez"}), text("What should it say?")]
    [ex] = send(client, "WhatsApp Kudez")["executions"]
    assert ex["status"] == "failed"


def test_upload_survives_a_lost_connection(sarvam, monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.sarvam.client.time.sleep", lambda _: None)
    sarvam.replies = [httpx.ConnectError("lost")] * 3
    with pytest.raises(AIUnavailable):
        sarvam.service().start_transcript(str(tmp_path / "a.aac"))
    assert len(sarvam.requests) == 3
