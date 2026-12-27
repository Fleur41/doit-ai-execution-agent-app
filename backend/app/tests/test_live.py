"""Live words, with the real Sarvam package talking to a pretend Sarvam on this computer."""

import base64
import json
import threading
from types import SimpleNamespace

import pytest
from sarvamai.environment import SarvamAIEnvironment
from starlette.websockets import WebSocketDisconnect
from websockets.sync.server import serve

from app.services.voice import live

URL = "/api/v1/voice/live"
SOUND = b"\x01\x02" * 1600


def said(index, text, kind="partial", language="en-IN"):
    return {"event": f"transcript.{kind}", "utterance_idx": index, "text": text, "language": language}


END = {"event": "session.end", "request_id": "r"}


@pytest.fixture
def speech(monkeypatch, sarvam):
    """`early` is answered to the first sound, `late` once the speaker is finished."""
    fake = SimpleNamespace(early=[], late=[END], sound=b"", path="", key="", close=False, biggest=0)

    def talk(ws):
        fake.path, fake.key = ws.request.path, ws.request.headers.get("api-subscription-key")
        ws.send(json.dumps({"event": "session.begin", "session_id": "s", "request_id": "r"}))
        for raw in ws:
            message = json.loads(raw)
            if message["event"] == "audio_input":
                piece = base64.b64decode(message["audio"])
                fake.sound, first = fake.sound + piece, not fake.sound
                fake.biggest = max(fake.biggest, len(piece))
                if fake.close:
                    return
                for event in fake.early if first else ():
                    ws.send(json.dumps(event))
            else:
                for event in fake.late:
                    ws.send(json.dumps(event))

    with serve(talk, "127.0.0.1", 0) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.socket.getsockname()[1]
        monkeypatch.setattr(SarvamAIEnvironment.PRODUCTION, "production", f"ws://127.0.0.1:{port}")
        yield fake
        server.shutdown()


def token(client):
    return client.headers["Authorization"].removeprefix("Bearer ")


def closed(socket):
    with pytest.raises(WebSocketDisconnect) as gone:
        while True:
            socket.receive_json()
    return gone.value.code


def test_words_arrive_while_speaking(client, speech):
    speech.early = [said(0, "Call"), said(0, "Call mum"), said(0, "Call mum."), said(0, "Call mum.", "final")]
    speech.late = [said(1, "And pay rent"), said(1, "And pay the rent.", "final"), END]
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        socket.send_bytes(SOUND)
        seen = [socket.receive_json() for _ in range(3)]
        assert [m["text"] for m in seen] == ["Call", "Call mum", "Call mum."] and not any(m["done"] for m in seen)
        socket.send_bytes(b"\0\0" * 20_000)
        socket.send_text("end")
        assert socket.receive_json()["text"] == "Call mum. And pay rent"
        assert socket.receive_json()["text"] == "Call mum. And pay the rent."
        assert socket.receive_json() == {"text": "Call mum. And pay the rent.", "language": "en-IN", "done": True}
        assert closed(socket) == 1000
    assert speech.sound == SOUND + b"\0\0" * 20_000 and speech.biggest <= live.MAX_FRAME
    assert "language_code=auto" in speech.path and "saaras%3Av4" in speech.path and speech.key == "test-key"


def test_the_language_of_the_longest_part_counts(client, speech):
    speech.late = [said(0, "OK", "final"), said(1, "ମୋତେ ପଢ଼ିବାକୁ ହେବ", "final", "or-IN"), END]
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        socket.send_text("end")
        while not (last := socket.receive_json())["done"]:
            pass
    assert last["language"] == "od-IN"


@pytest.mark.parametrize("late", [
    [END],  # nothing was heard
    [said(0, "Half a sen"), END],
    [{"event": "error", "code": "quota", "is_fatal": True, "message": "secret detail"}],
])
def test_what_is_not_complete_is_never_called_done(client, speech, late):
    speech.late = late
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        socket.send_bytes(SOUND)
        socket.send_text("end")
        assert closed(socket) == 1011


def test_sarvam_going_away_ends_it(client, speech, monkeypatch):
    speech.close = True
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        socket.send_bytes(SOUND)
        assert closed(socket) == 1011
    monkeypatch.setattr(SarvamAIEnvironment.PRODUCTION, "production", "ws://127.0.0.1:1")
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        assert closed(socket) == 1011


def test_it_does_not_go_on_for_ever(client, speech, monkeypatch):
    monkeypatch.setattr(live, "MAX_BYTES", 5000)
    monkeypatch.setattr(live, "QUIET_SECONDS", 0.2)
    for frames in (2, 1):  # too much sound, and none any more
        with client.websocket_connect(URL) as socket:
            socket.send_text(token(client))
            for _ in range(frames):
                socket.send_bytes(SOUND)
            assert closed(socket) == 1011


def test_strangers_are_turned_away(client, speech):
    for sign in ("nonsense", ""):
        with client.websocket_connect(URL) as socket:
            socket.send_text(sign)
            assert closed(socket) == 1008
    for _ in range(20):
        with client.websocket_connect(URL) as socket:
            socket.send_text(token(client))
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        assert closed(socket) == 1008
    assert speech.sound == b""


def test_without_a_key_there_are_no_live_words(client):
    with client.websocket_connect(URL) as socket:
        socket.send_text(token(client))
        assert closed(socket) == 1011
