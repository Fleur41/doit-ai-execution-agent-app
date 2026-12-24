import base64

import httpx

from app.services.sarvam.client import clip
from app.tests.fakes import text

V = "/api/v1/voice"
AUDIO = {"audio": ("blob", b"\x1aE\xdf\xa3data", "audio/webm;codecs=opus")}


def test_transcribe_sends_saaras_v4(client, sarvam):
    sarvam.replies = [{"transcript": " मुझे पढ़ना है ", "language_code": "hi-IN"}]
    assert client.post(f"{V}/transcribe", files=AUDIO).json() == {"text": "मुझे पढ़ना है", "language": "hi-IN"}
    sent = sarvam.requests[0]
    assert sent.url.path == "/speech-to-text"
    assert b"saaras:v4" in sent.content and b"Content-Type: audio/webm\r\n" in sent.content


def test_transcribe_failures(client, sarvam):
    def post(files=AUDIO):
        res = client.post(f"{V}/transcribe", files=files)
        return res.status_code, res.json()["error"]["code"]

    assert post({"audio": ("x.exe", b"MZ", "application/x-msdownload")}) == (400, "unsupported_audio")
    assert post({"audio": ("x", b"0" * (8 * 1024 * 1024 + 1), "audio/wav")}) == (400, "audio_too_large")
    sarvam.replies = [{"transcript": ""}, httpx.Response(400, json={}), httpx.Response(503, json={})]
    assert [post() for _ in range(3)] == [(400, "no_speech"), (400, "bad_audio"), (503, "voice_unavailable")]


def test_speak_uses_bulbul_v4(client, sarvam):
    sarvam.replies = [{"audios": [base64.b64encode(b"ID3mp3").decode()]}]
    res = client.post(f"{V}/speak", json={"text": "**Hello**", "language": "ta-IN"})
    assert (res.content, res.headers["content-type"]) == (b"ID3mp3", "audio/mpeg")
    body = sarvam.body()
    assert (body["text"], body["model"], body["speaker"]) == ("Hello", "bulbul:v4-flash", "gokul_ta_narration")
    assert (body["language_code"], body["output_audio_codec"]) == ("ta-IN", "mp3")


def test_voice_without_a_key_says_so(client):
    assert client.get("/api/v1/system/status").json()["ai_enabled"] is False
    res = client.post(f"{V}/speak", json={"text": "Hi"})
    assert (res.status_code, res.json()["error"]["code"]) == (503, "voice_unavailable")


def test_briefing_uses_real_numbers_and_translates(client, sarvam, add_task):
    task = add_task("Pay rent")
    client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
    english = client.get(f"{V}/briefing").json()
    assert "finished 1 of 1 task today" in english["text"] and not sarvam.requests
    client.patch("/api/v1/users/me/preferences", json={"language": "hi-IN"})
    sarvam.replies = [text("नमस्ते"), httpx.Response(500, json={})]
    assert client.get(f"{V}/briefing").json() == {"text": "नमस्ते", "language": "hi-IN"}
    assert client.get(f"{V}/briefing").json()["language"] == "en-IN"  # falls back to the untranslated text


def test_clip_ends_on_a_sentence():
    assert clip("One. Two. Three is long", 12) == "One. Two."
