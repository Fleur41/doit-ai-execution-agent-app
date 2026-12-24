"""Connecting a Google account. The browser goes to Google and comes back to /google/callback.

On the website, a cookie ties the answer to the browser that asked. The Android app asks in its own name, and the answer
comes back through the phone's browser, which has no such cookie. So /callback only hands it to the app, and the app
finishes with /google/finish, signed in and with the ticket it was given at the start."""

import secrets
from datetime import timedelta
from html import escape
from urllib.parse import urlencode

import jwt
from fastapi import APIRouter, Cookie, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import Field

from app.api.deps import CurrentUser, Db
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import hit
from app.core.security import ALGORITHM
from app.models import User
from app.schemas.agent import CalendarEvent
from app.schemas.common import ApiModel, StrictInput
from app.services.google.client import GoogleService, authorize_url, is_configured, new_secret

router = APIRouter(prefix="/google", tags=["google"])
COOKIE, PATH = "doit_google", "/api/v1/google"
APP = "app."  # how the state of a sign-in from the Android app begins
# Names the package, so that no other app on the phone can pick up the answer.
APP_LINK = "intent://google?{answer}#Intent;scheme=doit;package=com.fleur41.doit;end"
APP_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>DOIT</title>
<meta name="viewport" content="width=device-width">
<body style="font:18px system-ui;text-align:center;padding:20vh 24px">
<p>Almost done.</p><p><a href="{link}" style="color:#6d28d9;font-weight:600">Go back to DOIT</a></p>
<script>location.replace(document.querySelector("a").href)</script></body></html>"""


class GoogleStatus(ApiModel):
    available: bool  # the server has a Google client
    email: str | None
    can_send: bool
    can_schedule: bool


class GoogleStart(ApiModel):
    url: str
    ticket: str | None = None  # for the app only


class GoogleFinish(StrictInput):
    ticket: str = Field(max_length=2000)
    state: str = Field("", max_length=200)
    code: str = Field("", max_length=2000)
    error: str = Field("", max_length=200)


class GoogleResult(ApiModel):
    result: str  # connected | partly | cancelled | expired | failed


@router.get("", response_model=GoogleStatus)
def status(db: Db, user: CurrentUser):
    google = GoogleService(db, user)
    return GoogleStatus(
        available=is_configured(), email=google.account.email if google.account else None,
        can_send=google.can_send, can_schedule=google.can_schedule,
    )


@router.get("/events", response_model=list[CalendarEvent])
def events(db: Db, user: CurrentUser):
    return GoogleService(db, user).events() or []


@router.post("/connect", response_model=GoogleStart)
def connect(user: CurrentUser, response: Response, app: bool = False):
    hit("google", str(user.id), 10)
    if not is_configured():
        raise AppError("Google is not set up on this server yet.", code="google_off")
    s = get_settings()
    state, verifier = (APP if app else "") + secrets.token_urlsafe(32), new_secret()
    # The cookie ties the answer from Google to this browser and this user, so nobody can slip in another account.
    claims = {
        "typ": "google", "sub": str(user.id), "state": state, "verifier": verifier,
        "exp": utcnow() + timedelta(minutes=10),
    }
    ticket = jwt.encode(claims, s.jwt_secret_key, algorithm=ALGORITHM)
    if app:
        return GoogleStart(url=authorize_url(state, verifier), ticket=ticket)
    response.set_cookie(
        COOKIE, ticket, max_age=600, path=PATH, httponly=True, samesite="lax", secure=s.cookie_secure,
    )
    return GoogleStart(url=authorize_url(state, verifier))


@router.get("/callback", include_in_schema=False)
def callback(db: Db, state: str = "", code: str = "", error: str = "", doit_google: str | None = Cookie(None)):
    if state.startswith(APP):
        answer = urlencode({k: v for k, v in (("state", state), ("code", code), ("error", error)) if v})
        page = APP_PAGE.format(link=escape(APP_LINK.format(answer=answer)))
        return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    result = _finish(db, state, code, error, doit_google)
    target = f"{get_settings().cors_origins[0]}/settings?" + urlencode({"google": result})
    response = RedirectResponse(target, status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


@router.post("/finish", response_model=GoogleResult)
def finish(data: GoogleFinish, db: Db, user: CurrentUser):
    hit("google", str(user.id), 10)
    return GoogleResult(result=_finish(db, data.state, data.code, data.error, data.ticket, user))


def _finish(db: Db, state: str, code: str, error: str, ticket: str | None, asking: User | None = None) -> str:
    if error:
        return "cancelled"
    try:
        claims = jwt.decode(
            ticket or "", get_settings().jwt_secret_key, algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "typ", "state", "verifier"]},
        )
    except jwt.PyJWTError:
        return "expired"
    if claims["typ"] != "google" or not code or not secrets.compare_digest(claims["state"].encode(), state.encode()):
        return "expired"
    user = db.get(User, claims["sub"])
    if user is None or (asking and asking.id != user.id):
        return "expired"
    google = GoogleService(db, user)
    try:
        google.connect(code, claims["verifier"])
    except AppError:
        return "failed"
    return "connected" if google.can_send and google.can_schedule else "partly"


@router.delete("", status_code=204)
def disconnect(db: Db, user: CurrentUser):
    GoogleService(db, user).disconnect()
