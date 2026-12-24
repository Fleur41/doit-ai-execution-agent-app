"""Connecting a Google account. The browser goes to Google and comes back to /google/callback."""

import secrets
from datetime import timedelta
from urllib.parse import urlencode

import jwt
from fastapi import APIRouter, Cookie, Response
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentUser, Db
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import hit
from app.core.security import ALGORITHM
from app.models import User
from app.schemas.agent import CalendarEvent
from app.schemas.common import ApiModel
from app.services.google.client import GoogleService, authorize_url, is_configured, new_secret

router = APIRouter(prefix="/google", tags=["google"])
COOKIE, PATH = "doit_google", "/api/v1/google"


class GoogleStatus(ApiModel):
    available: bool  # the server has a Google client
    email: str | None
    can_send: bool
    can_schedule: bool


class GoogleStart(ApiModel):
    url: str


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
def connect(user: CurrentUser, response: Response):
    hit("google", str(user.id), 10)
    if not is_configured():
        raise AppError("Google is not set up on this server yet.", code="google_off")
    s = get_settings()
    state, verifier = secrets.token_urlsafe(32), new_secret()
    # The cookie ties the answer from Google to this browser and this user, so nobody can slip in another account.
    claims = {
        "typ": "google", "sub": str(user.id), "state": state, "verifier": verifier,
        "exp": utcnow() + timedelta(minutes=10),
    }
    response.set_cookie(
        COOKIE, jwt.encode(claims, s.jwt_secret_key, algorithm=ALGORITHM), max_age=600, path=PATH,
        httponly=True, samesite="lax", secure=s.cookie_secure,
    )
    return GoogleStart(url=authorize_url(state, verifier))


@router.get("/callback", include_in_schema=False)
def callback(db: Db, state: str = "", code: str = "", error: str = "", doit_google: str | None = Cookie(None)):
    result = _finish(db, state, code, error, doit_google)
    target = f"{get_settings().cors_origins[0]}/settings?" + urlencode({"google": result})
    response = RedirectResponse(target, status_code=303)
    response.delete_cookie(COOKIE, path=PATH)
    return response


def _finish(db: Db, state: str, code: str, error: str, cookie: str | None) -> str:
    if error:
        return "cancelled"
    try:
        claims = jwt.decode(
            cookie or "", get_settings().jwt_secret_key, algorithms=[ALGORITHM],
            options={"require": ["exp", "sub", "typ", "state", "verifier"]},
        )
    except jwt.PyJWTError:
        return "expired"
    if claims["typ"] != "google" or not code or not secrets.compare_digest(claims["state"].encode(), state.encode()):
        return "expired"
    user = db.get(User, claims["sub"])
    if user is None:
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
