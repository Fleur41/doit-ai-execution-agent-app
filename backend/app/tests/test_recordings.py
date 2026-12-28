"""Recorded meetings: upload, minutes, and passing them on."""

import io
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import get_args

import httpx
import pytest

from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.session import new_session
from app.main import app
from app.models import Recording, User
from app.schemas.auth import Language
from app.services.ai.promises import LANGUAGES, _days, _due, _Promise, by_words, corrections
from app.services.recordings.service import GIVE_UP, RecordingService
from app.services.recordings.speakers import speakers
from app.services.sarvam.client import AIUnavailable, get_sarvam
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, send

URL = "/api/v1/recordings"
SAID = "Speaker 1: We launch on Monday.\nSpeaker 2: Agreed, thank you."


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


def upload(client, client_id=None, mime="audio/aac", name="m", **fields):
    data = {"client_id": str(client_id or uuid.uuid4()), "started_at": utcnow().isoformat(), "seconds": 60} | fields
    return client.post(URL, data=data, files={"audio": (name, io.BytesIO(b"sound"), mime)})


def work(speech, recording_id):
    with new_session() as db:
        recording = db.get(Recording, uuid.UUID(recording_id))
        RecordingService(db, db.get(User, recording.user_id), speech).advance(recording)


def ready(client, sarvam, speech, title="Launch", **fields):
    minutes = text("Launch, 24 December\nDecisions\n- Launch on Monday")
    sarvam.replies = [text('{"found": []}')] * 2 + [minutes]
    rec = upload(client, title=title, **fields).json()
    work(speech, rec["id"])
    return rec


def test_minutes_are_written(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    assert rec["status"] == "processing"
    assert "Speaker 2: Agreed, thank you." in sarvam.body()["messages"][1]["content"]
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


@pytest.mark.parametrize(
    "mime, name, ending",
    [
        ("audio/mpeg", "call.mp3", "mp3"), ("audio/mp4", "m", "m4a"), ("audio/x-m4a", "m", "m4a"),
        ("audio/ogg; codecs=opus", "PTT-1.opus", "ogg"), ("audio/x-wav", "m", "wav"),
        ("audio/webm;codecs=opus", "m", "webm"), ("application/octet-stream", "Voice 1.M4A", "m4a"),
    ],
)
def test_files_from_other_recorders(client, speech, mime, name, ending):
    paths = []
    speech.start_transcript = lambda path: paths.append(path) or "job"
    assert upload(client, mime=mime, name=name).status_code == 201
    assert paths[0].endswith(f"meeting.{ending}")


def test_files_without_sound_are_refused(client, speech):
    others = (("application/octet-stream", "notes.pdf"), ("video/mp4", "film.mp4"), ("audio/midi", "song.mid"))
    for mime, name in others:
        assert upload(client, mime=mime, name=name).json()["error"]["code"] == "unsupported_audio"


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


def promises(*found, message=None):
    """Who the speakers are, then what they promised, both asked twice, then a message to someone who promised."""
    return [text('{"found": []}')] * 2 + [text(json.dumps({"promises": found}))] * 2 + [text(message)] * bool(message)


def promise(title, who="Asha", **extra):
    base = {"sentence": 1, "who": who, "steps": ["Start"], "minutes": 30, "priority": "high", "day": None}
    base |= {"before": False, "time": None}
    return base | {"title": title} | extra


def test_a_meeting_becomes_a_plan_and_messages(client, sarvam, speech, db):
    rec = ready(client, sarvam, speech)
    venue = promise("Book the venue", who="", minutes=32)
    said = [venue, promise("Fix it", who="Daniel"), promise("x", who="Speaker 2")]
    sarvam.replies = promises(*said, message="Thanks for today, Daniel.")
    reply = client.post(f"{URL}/{rec['id']}/follow-up").json()
    plan, message = reply["executions"]
    assert "Daniel" in reply["content"] and "decide who does it: “Book the venue”" in reply["content"]
    assert "never said also promised this: x." in reply["content"]
    assert plan["preview"]["tasks"][0]["title"] == "Book the venue" and plan["status"] == "proposed"
    assert plan["preview"]["tasks"][0]["description"] == "From the meeting: “We launch on Monday.”"
    assert plan["preview"]["tasks"][0]["estimated_minutes"] == 30
    assert message["preview"]["app"] == "WhatsApp" and message["preview"]["to"] == "Daniel"
    assert message["preview"]["message"] == "Thanks for today, Daniel."
    assert client.get("/api/v1/tasks").json()["total"] == 0

    assert decide(client, plan).json()["status"] == "executed"
    assert client.get("/api/v1/tasks").json()["total"] == 1
    shown = client.get(f"/api/v1/agent/conversations/{reply['conversation_id']}/messages").json()
    assert [m["role"] for m in shown] == ["user", "assistant"] and len(shown[1]["executions"]) == 2


def test_each_message_only_has_that_persons_promises(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    first = utcnow().date()
    soon, later = first + timedelta(days=3), first + timedelta(days=9)
    said = [
        promise("Fix the page", who="Daniel", day=f"{soon.day} {soon:%B}", time="12:00"),
        promise("Write the news"),
        promise("Send photos", who="Mercy"),
        promise("Order a cake", who="daniel ", day=f"{later.day} {later:%B}", time="?"),
    ]
    seen = len(sarvam.requests)
    sarvam.replies = [*promises(*said), httpx.Response(500), text("Hi [name]")]  # so a plain list has to do
    reply = client.post(f"{URL}/{rec['id']}/follow-up").json()
    asked = [json.loads(json.loads(r.content)["messages"][1]["content"]) for r in sarvam.requests[seen + 4:]]
    by = [f"{soon:%A} at 12:00", f"{later:%A}, {later.day} {later:%B}"]
    assert {a["to"]: a["promised"] for a in asked} == {
        "Daniel": [{"what": "fix the page", "by": by[0]}, {"what": "order a cake", "by": by[1]}],
        "Mercy": [{"what": "send photos"}],
    }
    daniel, mercy = (e["preview"] for e in reply["executions"][1:])
    assert daniel["message"].endswith(f"\n- Fix the page, by {by[0]}\n- Order a cake, by {by[1]}")
    assert mercy["to"] == "Mercy" and mercy["message"].endswith("you would do:\n- Send photos")


def test_a_meeting_without_promises(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    sarvam.replies = promises()
    reply = client.post(f"{URL}/{rec['id']}/follow-up").json()
    assert reply["executions"] == [] and "nothing to follow up" in reply["content"]


def test_follow_up_needs_own_and_finished_minutes(client, make_client, sarvam, speech):
    waiting = upload(client).json()
    assert client.post(f"{URL}/{waiting['id']}/follow-up").status_code == 400
    assert make_client("sam@example.com").post(f"{URL}/{waiting['id']}/follow-up").status_code == 404


def test_deadlines_come_from_the_calendar_and_quotes_are_checked(client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    due, after = ((utcnow() + timedelta(days=n)).date() for n in (2, 3))
    call = promise("Call Sam", day=f"{after:%A}", before=True, sentence=99)
    mine = [call, promise("Write", day=f"{due.day} {due:%B}", time="noonish"), promise("")]
    sarvam.replies = [text("?")] * 2 + [text("{}"), promises(*mine)[2]]  # the first answer is unusable
    tasks = client.post(f"{URL}/{rec['id']}/follow-up").json()["executions"][0]["preview"]["tasks"]
    assert len(tasks) == 2 and all(t["deadline"].startswith(f"{due}T17:00") for t in tasks)
    assert tasks[0]["description"] == ""


def test_names_replace_speaker_numbers(client, sarvam, speech):
    speech.said = (
        "Speaker 1: Daniel, the page?\nSpeaker 2: I will fix it. Speaker 1: is not a line.\n"
        "Speaker 1: Thanks. Mercy is ill.\nSpeaker 3: Peter?\nSpeaker 4: Yes.\nSpeaker 3: Thank you Paul."
    )
    rec = ready(client, sarvam, speech)
    found = [
        {"line": 1, "words": "", "name": "Daniel", "kind": "question"},
        {"line": 3, "words": "", "name": "Mercy", "kind": "mention"},
        {"line": 3, "words": "", "name": "Invented", "kind": "question"},
        {"line": 4, "words": "", "name": "Peter", "kind": "question"},
        {"line": 6, "words": "", "name": "Paul", "kind": "reply"},  # so Speaker 4 could be either
        {"line": 99, "words": "", "name": "Daniel", "kind": "reply"},
    ]
    sarvam.replies = [text(json.dumps({"found": found}))] * 2 + promises()[2:]
    client.post(f"{URL}/{rec['id']}/follow-up")
    seen = json.loads(json.loads(sarvam.requests[-1].content)["messages"][1]["content"])["transcript"]
    assert seen[1:4] == ["2. Daniel: I will fix it.", "3. Daniel: Speaker 1: is not a line.", "4. Speaker 1: Thanks."]
    assert seen[-1] == "8. Speaker 3: Thank you Paul." and "Speaker 4: Yes." in seen[-2]


@pytest.mark.parametrize("heard", [["Daniel Asha"], ["Daniel"], ["Daniel", "Asha"]])
def test_two_names_heard_as_one(client, sarvam, speech, heard):
    speech.said = (
        "Speaker 1: Hi.\nSpeaker 2: I will fix it.\n"
        "Speaker 1: Thank you, Daniel Asha. Can you write?\nSpeaker 3: Yes."
    )
    rec = ready(client, sarvam, speech)
    found = [{"line": 3, "words": "", "name": name, "kind": "question"} for name in heard]
    sarvam.replies = [text(json.dumps({"found": found}))] * 2 + promises()[2:]
    client.post(f"{URL}/{rec['id']}/follow-up")
    seen = json.loads(json.loads(sarvam.requests[-1].content)["messages"][1]["content"])["transcript"]
    assert "2. Daniel: I will fix it." in seen and seen[-1] == "5. Asha: Yes."


def test_noise_is_not_a_meeting(client, sarvam, speech):
    speech.said = "Speaker 1: मैं देख रहा हूँ, मैं देख रहा हूँ।\nSpeaker 2: हाँ।"
    rec = upload(client).json()
    work(speech, rec["id"])
    seen = client.get(f"{URL}/{rec['id']}").json()
    assert seen["status"] == "failed" and "Hardly any speech" in seen["error"]


def test_minutes_and_follow_up_use_the_same_names(client, sarvam, speech):
    speech.said = (
        "Speaker 1: Who fixes the page?\nSpeaker 2: I will fix it.\n"
        "Speaker 1: Thank you, Daniel Asha. Can you write?\nSpeaker 3: Yes."
    )
    rec = upload(client).json()
    names = text(json.dumps({"found": [{"line": 3, "words": "", "name": "Daniel Asha", "kind": "reply"}]}))
    sarvam.replies = [names, names, text("Minutes")]
    work(speech, rec["id"])
    said = client.get(f"{URL}/{rec['id']}").json()["transcript"]
    assert "\nDaniel: I will fix it.\n" in said and "Thank you, Daniel. Asha, Can you write?\nAsha: Yes." in said
    assert "Asha: Yes." in sarvam.body()["messages"][1]["content"]

    sarvam.replies = promises()[2:]  # the names are not asked for again
    assert "Nobody promised" in client.post(f"{URL}/{rec['id']}/follow-up").json()["content"]


def name(client, rec, speaker, new):
    return client.post(f"{URL}/{rec['id']}/speakers", json={"speaker": speaker, "name": new})


def test_speakers_get_their_names(client, sarvam, speech, db):
    lines = [
        "Speaker 1: Speaker 2: is you.", "Speaker 2: Yes.", "Speaker 21: Hello: all.", "Speaker 2: I will bake it.",
    ]
    speech.said = "\n".join(lines)
    rec = ready(client, sarvam, speech)
    db.query(Recording).update({"minutes": "To do\n- Speaker 2: bake\n- Speaker 21 waits for Speaker 2's cake"})
    db.commit()
    seen = client.get(f"{URL}/{rec['id']}").json()["speakers"]
    assert [s["name"] for s in seen] == ["Speaker 1", "Speaker 2", "Speaker 21"]
    assert seen[1]["said"] == "I will bake it."

    named = name(client, rec, "Speaker 2", r"  Zoë   \1 ").json()
    assert named["transcript"].split("\n") == [lines[0], r"Zoë \1: Yes.", lines[2], r"Zoë \1: I will bake it."]
    assert named["minutes"] == "To do\n- Zoë \\1: bake\n- Speaker 21 waits for Zoë \\1's cake"
    assert name(client, rec, r"Zoë \1", "Zoë").json()["speakers"][1]["name"] == "Zoë"  # a mistake can be put right
    both = name(client, rec, "Speaker 21", "zoë").json()  # one person who was heard as two
    assert [s["name"] for s in both["speakers"]] == ["Speaker 1", "Zoë"]

    sarvam.replies = promises()[2:]  # the names are used, and not guessed again
    client.post(f"{URL}/{rec['id']}/follow-up")
    assert "Zoë: I will bake it." in sarvam.requests[-1].content.decode()


def test_names_that_are_refused(client, make_client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    for new in ("", "  ", "Ann: Bo", "speaker 9"):
        assert name(client, rec, "Speaker 1", new).json()["error"]["code"] == "bad_name"
    assert name(client, rec, "Speaker 1", "x" * 61).status_code == 422
    assert name(client, rec, "Speaker 7", "Ann").json()["error"]["code"] == "no_speaker"
    assert name(make_client("other@example.com"), rec, "Speaker 1", "Ann").status_code == 404
    assert name(client, upload(client).json(), "Speaker 1", "Ann").json()["error"]["code"] == "not_ready"
    assert client.get(f"{URL}/{rec['id']}").json()["transcript"] == SAID


@pytest.mark.parametrize(
    "said, names",
    [
        ("Remember: buy milk.", []), ("One.\nTwo: three.", []), ("", []), ("Speaker 1: Hi.", ["Speaker 1"]),
        ("Ann: Hi.\nBo: Hello.\nAn", ["Ann", "Bo"]), ("Speaker 1: Hi.\nand more\nNote: x", ["Speaker 1"]),
    ],
)
def test_who_speaks(said, names):
    assert [s.name for s in speakers(said)] == names


def test_minutes_can_be_corrected(client, make_client, sarvam, speech):
    rec = ready(client, sarvam, speech)
    url = f"{URL}/{rec['id']}"
    changed = client.patch(url, json={"minutes": "  Launch\n- Launch on Tuesday\n"}).json()
    assert changed["minutes"] == "Launch\n- Launch on Tuesday" and changed["title"] == "Launch"
    assert client.patch(url, json={"title": " Bakery launch "}).json()["title"] == "Bakery launch"
    seen = client.get(url).json()
    assert seen["minutes"] == changed["minutes"] and seen["transcript"] == SAID
    assert client.get("/api/v1/search?q=tuesday").json()["meetings"][0]["title"] == "Bakery launch"

    for bad in ({"minutes": " "}, {"title": ""}, {"title": "x" * 201}, {"minutes": "x" * 50_001}, {"transcript": "x"}):
        assert client.patch(url, json=bad).status_code == 422
    assert make_client("other@example.com").patch(url, json={"title": "Mine"}).status_code == 404
    new = f"{URL}/{upload(client).json()['id']}"
    assert client.patch(new, json={"title": "A"}).json()["error"]["code"] == "not_ready"
    assert client.get(url).json() == seen


def test_every_language_has_a_name():
    assert set(LANGUAGES) == set(get_args(Language))


def test_a_day_is_the_next_one():
    days = _days(date(2026, 12, 25))  # a Friday
    assert days["today"] == date(2026, 12, 25) and days["tomorrow"] == days["Saturday"] == date(2026, 12, 26)
    assert days["Thursday"] == date(2026, 12, 31) and days["Friday"] == date(2027, 1, 1)
    assert days["Monday next week"] == date(2026, 12, 28) and days["Friday next week"] == date(2027, 1, 1)
    assert days["8 January"] == date(2027, 1, 8) and "15 January" not in days
    assert _days(date(2026, 12, 21))["Friday next week"] == date(2027, 1, 1)  # a Monday


@pytest.mark.parametrize(
    "day, before, time, due",
    [
        ("Friday", True, None, "2026-12-31 17:00"), ("Friday", False, None, "2027-01-01 17:00"),
        ("Friday", True, "12:00", "2027-01-01 12:00"), ("weekend", False, None, "2026-12-27 17:00"),
        ("weekend", True, None, "2026-12-25 17:00"), (None, True, None, "None"), ("someday", True, None, "None"),
    ],
)
def test_before_a_day(day, before, time, due):
    said = _Promise.model_validate(promise("Bake", day=day, before=before, time=time))
    assert str(_due(said, _days(date(2026, 12, 25)), UTC))[:16] == due


def test_before_the_end_of_a_day_is_that_day():
    said = _Promise.model_validate(promise("Bake", day="Friday", before=True, when="before the End of Friday"))
    assert str(_due(said, _days(date(2026, 12, 25)), UTC))[:10] == "2027-01-01"


def test_only_real_corrections_count():
    def changed(now, was="To do\n- Zoë: bake by Monday\n- Ann: sweep"):
        return [(c["was"], c["now"]) for c in corrections(Recording(drafted=was, minutes=now))]

    assert changed("anything", was=None) == [] == changed("To do\n\n- Zoë: bake by Monday \n- Ann: sweep\n")
    assert changed("To do\n- Zoë: bake by Monday") == []  # a removed line
    assert changed("To do\n- Zoë: bake by Friday\n- Ann: sweep\n- Order the sign") == [
        ("- Zoë: bake by Monday", "- Zoë: bake by Friday"), ("", "- Order the sign"),
    ]
    # A new line next to a changed one, before or after it:
    both = [("- Zoë: bake by Monday", "- Zoë: bake by Sunday"), ("", "- Order the sign")]
    assert changed("- Zoë: bake by Sunday\n- Order the sign", was="- Zoë: bake by Monday") == both
    assert changed("- Order the sign\n- Zoë: bake by Sunday", was="- Zoë: bake by Monday") == both[::-1]


def test_get_it_done_follows_the_corrections(client, sarvam, speech, db):
    speech.said = "Speaker 1: Who bakes?\nSpeaker 2: I will bake by Monday.\nSpeaker 1: Sweep, Ann."
    rec = ready(client, sarvam, speech)
    url = f"{URL}/{rec['id']}"
    db.query(Recording).update({"minutes": "- Speaker 2: bake by Monday"})
    db.commit()
    client.patch(url, json={"minutes": "- Speaker 2: bake by Friday"})
    client.patch(url, json={"minutes": "- Speaker 2: bake by Sunday\n- Zoë: order the sign\n- Paint"})
    name(client, rec, "Speaker 2", "Zoë")  # this is no correction
    edits = [
        {"sentence": 2, "corrections": [1, 3], "who": "Zoë", "said": "Zoë: I will bake by Sunday."},
        {"sentence": 3, "corrections": [1], "who": "", "said": "Sweep, Ann"},  # not changed at all
        {"sentence": 2, "corrections": [2], "who": "", "said": "I will order the sign."},
        {"sentence": 1, "corrections": [9], "who": "", "said": "Made up"},
        {"sentence": 99, "corrections": [1], "who": "", "said": "Made up"},
    ]
    sunday = utcnow().date() + timedelta(days=2)
    mine = [promise(f"Task {n}", sentence=n, day=f"{sunday:%A}") for n in (2, 3, 9)]
    sarvam.replies = [text(json.dumps({"sentences": edits}))] * 2 + promises(*mine)[2:]
    seen = len(sarvam.requests)
    [plan] = client.post(f"{url}/follow-up").json()["executions"]
    sent = [json.loads(json.loads(r.content)["messages"][1]["content"]) for r in sarvam.requests[seen:]]
    assert sent[0]["corrections"] == [
        {"number": 1, "was": "- Zoë: bake by Monday", "now": "- Zoë: bake by Sunday"},
        {"number": 2, "was": "", "now": "- Zoë: order the sign"}, {"number": 3, "was": "", "now": "- Paint"},
    ]
    assert sent[-1]["transcript"] == [
        "1. Speaker 1: Who bakes?", "2. Zoë: I will bake by Sunday.", "3. Speaker 1: Sweep, Ann.",
        "4. Zoë: I will order the sign.", "5. ?: Paint",  # the second one was left out by the model
    ]
    tasks = {t["title"]: t for t in plan["preview"]["tasks"]}
    assert tasks["Task 2"]["description"] == "From the meeting: “Zoë: bake by Sunday”"
    assert tasks["Task 3"]["description"] == "From the meeting: “Sweep, Ann.”" and not tasks["Task 9"]["description"]
    assert tasks["Task 2"]["deadline"].startswith(str(sunday))

    sarvam.replies = [text("?")] * 2  # better no answer than one that leaves the corrections out
    assert "your corrections" in client.post(f"{url}/follow-up").json()["error"]["message"]


def test_the_words_behind_a_date_are_shown(client, sarvam, speech):
    speech.said = "Speaker 1: I will bake before Friday.\nSpeaker 2: Fine, I will sweep by Monday noon, and paint."
    rec = ready(client, sarvam, speech)
    said = [
        promise("Bake", day="Friday", before=True, when=" Before  Friday."), promise("Rest", when="by Easter"),
        promise("Sweep", who="Daniel", day="Monday", time="12:00", when="by Monday noon"),
        promise("Paint", who="Daniel", when=""),
    ]
    sarvam.replies = promises(*said, message="Hi Daniel")
    plan, message = client.post(f"{URL}/{rec['id']}/follow-up").json()["executions"]
    bake, rest = plan["preview"]["tasks"]
    assert bake["due_words"] == "Before Friday" and rest["due_words"] == ""  # nobody said Easter
    sweep, paint = message["preview"]["dates"]
    assert (paint["what"], paint["deadline"], paint["due_words"]) == ("Paint", None, "")
    assert (sweep["what"], sweep["due_words"]) == ("Sweep", "by Monday noon") and "T12:00" in sweep["deadline"]

    edit = {"tasks": plan["preview"]["tasks"], "available_minutes": 120}
    edited = client.patch(f"/api/v1/agent/executions/{plan['id']}", json=edit).json()
    assert edited["preview"]["tasks"][0]["due_words"] == "Before Friday"
    assert decide(client, plan).json()["status"] == "executed"
    assert decide(client, message).json()["status"] == "executed"


def test_a_wrong_date_is_changed_before_approval(client, sarvam, speech):
    speech.said = "Speaker 1: I will bake before Friday, sweep by Monday, and paint."
    rec = ready(client, sarvam, speech)
    sarvam.replies = promises(
        promise("Bake", day="Friday", before=True, when="before Friday"),
        promise("Sweep", day="Monday", when="by Monday"), promise("Paint"),
    )
    [plan] = client.post(f"{URL}/{rec['id']}/follow-up").json()["executions"]
    url, tasks = f"/api/v1/agent/executions/{plan['id']}", plan["preview"]["tasks"]

    def edit(*deadlines):
        changed = [t | {"deadline": d} for t, d in zip(tasks, deadlines, strict=True)]
        return client.patch(url, json={"tasks": changed, "available_minutes": 240})

    late = edit("2020-01-01T12:00:00Z", tasks[1]["deadline"], None)
    assert late.status_code == 400 and "“Bake” has already passed" in late.json()["error"]["message"]

    chosen = (utcnow() + timedelta(days=9)).replace(microsecond=0).isoformat()
    bake, sweep, paint = edit(chosen, tasks[1]["deadline"], chosen).json()["preview"]["tasks"]
    assert (bake["due_words"], sweep["due_words"]) == ("", "by Monday")  # the user's own date is not from the meeting
    assert edit(chosen, None, chosen).json()["preview"]["tasks"][1]["deadline"] is None
    assert decide(client, plan).json()["status"] == "executed"
    saved = {t["title"]: t["deadline"] for t in client.get("/api/v1/tasks").json()["items"]}
    assert saved["Sweep"] is None
    assert {datetime.fromisoformat(saved[t]) for t in ("Bake", "Paint")} == {datetime.fromisoformat(chosen)}


@pytest.fixture
def to_daniel(client, sarvam, speech):
    """A WhatsApp message about two promises, the first with a date."""
    speech.said = "Speaker 1: Hello.\nSpeaker 2: I will sweep by Monday noon.\nSpeaker 2: And I will paint."
    rec = ready(client, sarvam, speech)
    said = [
        promise("Sweep", who="Daniel", sentence=2, day="Monday", time="12:00", when="by Monday noon"),
        promise("Paint", who="Daniel", sentence=3),
    ]
    sarvam.replies = promises(*said, message="Sweep by Monday, please")
    [card] = client.post(f"{URL}/{rec['id']}/follow-up").json()["executions"]
    return card


def fix(client, card, *dates, **more):
    return client.patch(f"/api/v1/agent/executions/{card['id']}/message", json={"dates": dates} | more)


def test_a_message_follows_its_corrected_dates(client, sarvam, to_daniel):
    monday = to_daniel["preview"]["dates"][0]["deadline"]
    chosen = (utcnow() + timedelta(days=9)).replace(hour=9, minute=30, second=0, microsecond=0)
    seen, sarvam.replies = len(sarvam.requests), [text("Sweep and paint, please")]
    fixed = fix(client, to_daniel, chosen.isoformat(), monday).json()["preview"]
    [asked] = [json.loads(json.loads(r.content)["messages"][1]["content"]) for r in sarvam.requests[seen:]]
    assert asked["promised"][0] == {"what": "sweep", "by": by_words(chosen, utcnow().date(), True)}
    assert fixed["message"] == "Sweep and paint, please"
    assert [d["due_words"] for d in fixed["dates"]] == ["", ""]  # the user's own dates are not from the meeting

    seen = len(sarvam.requests)
    assert fix(client, to_daniel, chosen.isoformat(), monday).json()["preview"] == fixed
    assert len(sarvam.requests) == seen  # nothing changed, so nothing is written again

    assert decide(client, to_daniel).json()["status"] == "executed"
    owed = {c["what"]: datetime.fromisoformat(c["due_at"]) for c in client.get("/api/v1/commitments").json()}
    assert owed == {"Sweep": chosen, "Paint": datetime.fromisoformat(monday)}
    assert fix(client, to_daniel, None, None).status_code == 409


def test_an_unchanged_date_is_said_as_before(client, sarvam, to_daniel):
    monday, by = (to_daniel["preview"]["dates"][0][k] for k in ("deadline", "by"))  # on a Monday, `by` has the date too
    sarvam.replies = [httpx.Response(500)]  # so a plain list has to do
    chosen = (utcnow() + timedelta(days=2)).isoformat()
    fixed = fix(client, to_daniel, monday, chosen).json()["preview"]
    assert f"\n- Sweep, by {by}\n- Paint, by " in fixed["message"]
    assert fixed["dates"][0] == to_daniel["preview"]["dates"][0]
    sarvam.replies = [httpx.Response(500)]
    assert fix(client, to_daniel, None, chosen).json()["preview"]["message"].count(", by ") == 1  # no date any more


def test_the_users_own_words_are_kept(client, sarvam, to_daniel):
    monday, seen = to_daniel["preview"]["dates"][0]["deadline"], len(sarvam.requests)
    fixed = fix(client, to_daniel, None, monday, message="Hi! Paint by Monday?").json()["preview"]
    assert fixed["message"] == "Hi! Paint by Monday?" and len(sarvam.requests) == seen
    assert [d["deadline"] for d in fixed["dates"]] == [None, monday]


def test_message_edits_that_are_refused(client, make_client, sarvam, to_daniel):
    late = fix(client, to_daniel, "2020-01-01T12:00:00Z", None)
    assert late.status_code == 400 and "“Sweep” has already passed" in late.json()["error"]["message"]
    assert fix(client, to_daniel, None).json()["error"]["code"] == "dates_missing"
    assert fix(client, to_daniel, None, None, message=" ").status_code == 422
    assert fix(make_client("sam@example.com"), to_daniel, None, None).status_code == 404
    sarvam.replies = [tool("send_in_app", {"app": "WhatsApp", "to": "Kudez", "message": "Hi"}), text("Tap Send.")]
    other = send(client, "Say hi to Kudez")["executions"][0]
    assert fix(client, other, None).json()["error"]["code"] == "not_editable"
