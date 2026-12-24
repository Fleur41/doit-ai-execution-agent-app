import base64
import json
from datetime import timedelta
from email import message_from_bytes
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest

from app.core.clock import utcnow
from app.core.config import get_settings
from app.models import GoogleAccount
from app.services.google import client as google
from app.tests.fakes import text, tool
from app.tests.test_agent import send
from app.tests.test_everyday import tomorrow

G = "/api/v1/google"
SCOPES = f"openid email {google.MAIL_SCOPE} {google.CALENDAR_SCOPE}"


class FakeGoogle:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.scopes, self.events = SCOPES, []
        self.refresh = httpx.Response(200, json={"access_token": "access-1", "expires_in": 3600})
        self.answer = httpx.Response(200, json={"id": "x", "htmlLink": "https://calendar.google.com/event"})

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url).split("?")[0]
        if url == google.TOKEN:
            if "authorization_code" not in request.content.decode():
                return self.refresh
            token = jwt.encode({"email": "asha@gmail.com"}, "x" * 32, algorithm="HS256")
            data = {"access_token": "a", "refresh_token": "secret-refresh", "scope": self.scopes, "id_token": token}
            return httpx.Response(200, json=data)
        if url == google.EVENTS and request.method == "GET":
            return httpx.Response(200, json={"items": self.events})
        if url == google.REVOKE:
            return httpx.Response(200)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def sent(self, url: str) -> list[httpx.Request]:
        return [r for r in self.requests if str(r.url).split("?")[0] == url and r.method == "POST"]


@pytest.fixture
def fake(monkeypatch):
    server = FakeGoogle()
    http = httpx.Client(transport=httpx.MockTransport(server.handler))
    monkeypatch.setattr(google, "get_http", lambda: http)
    monkeypatch.setattr(get_settings(), "google_client_id", "client-id")
    monkeypatch.setattr(get_settings(), "google_client_secret", "client-secret")
    google._access.clear()
    return server


def start(client) -> dict[str, list[str]]:
    return parse_qs(urlparse(client.post(f"{G}/connect").json()["url"]).query)


def finish(client, **params) -> str:
    res = client.get(f"{G}/callback", params=params, follow_redirects=False)
    assert res.status_code == 303
    return res.headers["location"]


@pytest.fixture
def connected(client, fake):
    assert finish(client, state=start(client)["state"][0], code="abc").endswith("/settings?google=connected")
    return fake


def test_not_offered_without_a_client(client):
    assert client.get(G).json() == {"available": False, "email": None, "can_send": False, "can_schedule": False}
    assert client.post(f"{G}/connect").status_code == 400


def test_connect_stores_an_encrypted_token(client, connected, db):
    assert client.get(G).json() == {
        "available": True, "email": "asha@gmail.com", "can_send": True, "can_schedule": True,
    }
    assert "secret-refresh" not in db.query(GoogleAccount).one().refresh_token
    exchange = parse_qs(connected.sent(google.TOKEN)[0].content.decode())
    assert exchange["code_verifier"] and exchange["redirect_uri"] == ["http://localhost:3000/api/v1/google/callback"]


def test_consent_asks_only_for_what_is_used(client, fake):
    query = start(client)
    assert query["scope"] == [SCOPES] and query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]


def test_callback_needs_the_browser_that_started(client, make_client, fake, db):
    state = start(client)["state"][0]
    assert finish(client, state="other", code="abc").endswith("google=expired")
    other = make_client("sam@example.com")
    assert finish(other, state=state, code="abc").endswith("google=expired")
    start(client)
    assert finish(client, error="access_denied").endswith("google=cancelled")
    assert db.query(GoogleAccount).count() == 0


def test_partial_permission(client, fake):
    fake.scopes = f"openid email {google.CALENDAR_SCOPE}"
    assert finish(client, state=start(client)["state"][0], code="abc").endswith("google=partly")
    assert client.get(G).json()["can_send"] is False


def test_disconnect_revokes(client, connected, db):
    assert client.delete(G).status_code == 204
    assert b"secret-refresh" in connected.sent(google.REVOKE)[0].content
    assert db.query(GoogleAccount).count() == 0


def propose_email(client, sarvam, **changes):
    args = {"to": "sam@example.com", "subject": "Late", "body": "Hi Sam,\nI will be late. ध"} | changes
    sarvam.replies = [tool("send_email", args), text("Ready.")]
    return send(client, "Email Sam that I will be late")["executions"][0]


def approve(client, execution, **body):
    return client.post(f"/api/v1/agent/executions/{execution['id']}/approve", json=body or None).json()


def test_email_is_sent_once_after_approval(client, connected, sarvam):
    ex = propose_email(client, sarvam)
    assert ex["preview"]["google"] is True and not connected.sent(google.SEND)
    done = approve(client, ex, google=True)
    assert done["status"] == "executed" and done["result"] == {"google": True, "to": "sam@example.com"}
    approve(client, ex, google=True)
    [request] = connected.sent(google.SEND)
    assert request.headers["authorization"] == "Bearer access-1"
    mail = message_from_bytes(base64.urlsafe_b64decode(json.loads(request.content)["raw"]))
    assert (mail["To"], mail["Subject"]) == ("sam@example.com", "Late")
    assert "ध" in mail.get_payload(decode=True).decode()


def test_opening_it_in_another_app_does_not_send_it_too(client, connected, sarvam):
    assert approve(client, propose_email(client, sarvam))["result"] == {"on_device": True}
    assert not connected.sent(google.SEND)


def test_email_needs_a_real_address_and_no_blanks(client, connected, sarvam):
    ex = propose_email(client, sarvam, to="Sam")
    assert approve(client, ex, google=True)["status"] == "failed"
    assert approve(client, ex, google=True, to="a@b.co\nBcc: x@y.co")["status"] == "failed"
    assert not connected.sent(google.SEND)
    assert approve(client, ex, google=True, to="sam@example.com")["status"] == "executed"

    blank = propose_email(client, sarvam, body="Hi [name]")
    assert blank["preview"]["google"] is False
    assert approve(client, blank, google=True)["status"] == "failed"


def test_unconfirmed_email_tells_the_user_to_check(client, connected, sarvam):
    connected.answer = httpx.ReadTimeout("slow")
    failed = approve(client, propose_email(client, sarvam), google=True)
    assert failed["status"] == "failed" and "Sent folder" in failed["error"]


def test_ended_permission_disconnects(client, connected, sarvam, db):
    ex = propose_email(client, sarvam)
    google._access.clear()
    connected.refresh = httpx.Response(400, json={"error": "invalid_grant"})
    failed = approve(client, ex, google=True)
    assert failed["status"] == "failed" and "Connect it again" in failed["error"]
    assert client.get(G).json()["email"] is None


def test_meeting_is_added_with_its_guests(client, connected, sarvam):
    ten = tomorrow(client, 10)
    args = {"title": "Launch", "starts_at": ten.isoformat(), "people": ["sam@example.com", "Ann"], "agenda": "Dates"}
    sarvam.replies = [tool("plan_meeting", args), text("Ready.")]
    [ex] = send(client, "Plan it")["executions"]
    assert ex["preview"]["google"] is True and ex["preview"]["guests"] == ["sam@example.com"]
    assert approve(client, ex, google=True)["result"]["link"].startswith("https://")
    [request] = connected.sent(google.EVENTS)
    event = json.loads(request.content)
    assert event["attendees"] == [{"email": "sam@example.com"}] and "Ann" in event["description"]
    assert event["id"] == ex["id"].replace("-", "") and request.url.params["sendUpdates"] == "all"


def test_google_events_reach_the_agent_and_the_planner(client, connected, sarvam, add_task):
    begins = utcnow() + timedelta(minutes=10)
    ends = begins + timedelta(hours=1)
    times = {"start": {"dateTime": begins.isoformat()}, "end": {"dateTime": ends.isoformat()}}
    mine = {"summary": "Budget review", **times}
    declined = mine | {"summary": "Skipped", "attendees": [{"self": True, "responseStatus": "declined"}]}
    day = {"summary": "Holiday", "start": {"date": "2030-01-01"}, "end": {"date": "2030-01-02"}}
    connected.events = [mine, declined, day]
    same = {"title": "Budget review", "starts_at": begins.isoformat(), "ends_at": ends.isoformat()}
    send(client, "Any meetings?", calendar=[same])
    prompt = sarvam.body()["messages"][0]["content"]
    assert prompt.count("Budget review") == 1 and "Skipped" not in prompt and "Holiday" in prompt
    assert [e["title"] for e in client.get(f"{G}/events").json()] == ["Budget review", "Holiday"]

    add_task("Update CV", estimated_minutes=50)
    plan = client.post("/api/v1/planner/proposals", json={"available_minutes": 240}).json()
    stamps = [(b["starts_at"], b["ends_at"]) for b in plan["blocks"]]
    limits = [f"{t:%Y-%m-%dT%H:%M:%S}" for t in (begins, ends)]
    assert stamps and all(e[:19] <= limits[0] or s[:19] >= limits[1] for s, e in stamps)


def app_start(client) -> tuple[str, str]:
    started = client.post(f"{G}/connect?app=true").json()
    return started["ticket"], parse_qs(urlparse(started["url"]).query)["state"][0]


def app_finish(client, **answer) -> str:
    return client.post(f"{G}/finish", json=answer).json()["result"]


def test_connect_from_the_app(client, fake, db):
    ticket, state = app_start(client)
    page = client.get(f"{G}/callback", params={"state": state, "code": 'a"><script>'}, follow_redirects=False)
    assert page.status_code == 200 and "package=com.fleur41.doit;end" in page.text and state in page.text
    assert 'a"><script>' not in page.text and page.headers["cache-control"] == "no-store"
    assert db.query(GoogleAccount).count() == 0  # the browser alone connects nothing

    assert app_finish(client, ticket=ticket, state=state, code="abc") == "connected"
    assert client.get(G).json()["email"] == "asha@gmail.com"


def test_only_the_app_that_asked_can_finish(client, make_client, fake, db):
    ticket, state = app_start(client)
    other = make_client("sam@example.com")
    assert app_finish(other, ticket=ticket, state=state, code="abc") == "expired"
    assert app_finish(client, ticket=ticket, state="app.other", code="abc") == "expired"
    assert app_finish(client, ticket="x", state=state, code="abc") == "expired"
    assert app_finish(client, ticket=ticket, state=state, error="access_denied") == "cancelled"
    assert db.query(GoogleAccount).count() == 0
