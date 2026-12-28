"""Gmail and Google Calendar for users who connect their account. The only module that talks to Google.

Google asks for two permissions: send email, and see and edit events. DOIT cannot read anyone's mail.
"""

import base64
import hashlib
import logging
import re
import secrets
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from functools import lru_cache
from html import unescape
from typing import Any
from urllib.parse import quote, urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.clock import day_bounds, local_day, zone
from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailable
from app.db.session import new_session
from app.models import GoogleAccount, User
from app.schemas.agent import CalendarEvent

log = logging.getLogger("doit.google")

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SEND = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
EVENTS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
MAIL_SCOPE = "https://www.googleapis.com/auth/gmail.send"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
CALENDAR_DAYS = 14
_EMAIL = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+")
_CALL = re.compile(
    r"https://(?:meet\.google\.com/|(?:[\w-]+\.)*zoom\.us/(?:j|my|w|s)/|teams\.microsoft\.com/(?:l/meetup-join|meet)/"
    r"|teams\.live\.com/meet/|(?:[\w-]+\.)+webex\.com/|meet\.jit\.si/)[^\s<>\"']+"
)

# Access tokens live for an hour. They are kept in memory only: {account id: (token, expiry)}.
_access: dict[str, tuple[str, float]] = {}


class GoogleDisconnected(AppError):
    code = "google_disconnected"


@lru_cache
def get_http() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(20, connect=5))


def is_email(text: str) -> bool:
    return text.isascii() and bool(_EMAIL.fullmatch(text))


def is_configured() -> bool:
    s = get_settings()
    return bool(s.google_client_id and s.google_client_secret)


def redirect_uri() -> str:
    return f"{get_settings().cors_origins[0]}/api/v1/google/callback"


def _box() -> Fernet:
    key = hashlib.sha256(b"google-refresh-token:" + get_settings().jwt_secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def new_secret() -> str:
    return secrets.token_urlsafe(48)


def authorize_url(state: str, verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return f"{AUTHORIZE}?" + urlencode({
        "client_id": get_settings().google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": f"openid email {MAIL_SCOPE} {CALENDAR_SCOPE}", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent",  # without consent, Google may leave out the refresh token
    })


class GoogleService:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self._account: GoogleAccount | None = None
        self._loaded = False

    @property
    def account(self) -> GoogleAccount | None:
        if not self._loaded:
            self._account = self.db.scalar(select(GoogleAccount).where(GoogleAccount.user_id == self.user.id))
            self._loaded = True
        return self._account if is_configured() else None

    @property
    def can_send(self) -> bool:
        return self.account is not None and MAIL_SCOPE in self.account.scopes.split()

    @property
    def can_schedule(self) -> bool:
        return self.account is not None and CALENDAR_SCOPE in self.account.scopes.split()

    # --- connecting ------------------------------------------------------------------------------------------

    def connect(self, code: str, verifier: str) -> GoogleAccount:
        s = get_settings()
        res = self._post(TOKEN, data={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "client_id": s.google_client_id, "client_secret": s.google_client_secret, "redirect_uri": redirect_uri(),
        })
        if res.status_code != 200:
            log.warning("google code exchange failed: %s", _reason(res))
            raise AppError("Google did not accept the sign-in. Please try again.", code="google_refused")
        data = res.json()
        if not data.get("refresh_token"):
            raise AppError("Google did not allow lasting access. Please try again.", code="google_refused")
        # The id token came straight from Google over TLS, so its signature needs no separate check.
        claims = jwt.decode(data["id_token"], options={"verify_signature": False})
        self.db.execute(delete(GoogleAccount).where(GoogleAccount.user_id == self.user.id))
        account = GoogleAccount(
            user_id=self.user.id, email=claims.get("email", ""), scopes=data.get("scope", ""),
            refresh_token=_box().encrypt(data["refresh_token"].encode()).decode(),
        )
        self.db.add(account)
        self.db.commit()
        self._account, self._loaded = account, True
        return account

    def disconnect(self) -> None:
        """Forget the account here, and tell Google to withdraw the permission."""
        account = self.db.scalar(select(GoogleAccount).where(GoogleAccount.user_id == self.user.id))
        if account is None:
            return
        _access.pop(str(account.id), None)
        try:
            token = _box().decrypt(account.refresh_token.encode()).decode()
            self._post(REVOKE, data={"token": token})
        except (InvalidToken, AppError):
            log.warning("could not revoke the google grant")
        self.db.delete(account)
        self.db.commit()

    # --- acting ----------------------------------------------------------------------------------------------

    def send_email(self, to: str, subject: str, body: str) -> None:
        if not self.can_send:
            raise GoogleDisconnected("Gmail is not connected. Connect Google in Settings.")
        if not is_email(to):
            raise AppError("Enter the full email address, such as sam@example.com.", code="bad_address")
        message = EmailMessage()
        message["To"] = to
        message["Subject"] = " ".join(subject.split())  # a line break here would start another header
        message.set_content(body)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        try:
            self._call("POST", SEND, json={"raw": raw})
        except httpx.TransportError as exc:
            raise ServiceUnavailable("Gmail didn't confirm. Check your Sent folder before you try again.") from exc

    def add_meeting(
        self, key: str, title: str, starts_at: datetime, ends_at: datetime, place: str, notes: str,
        guests: Sequence[str] = (),
    ) -> str:
        """`key` becomes the event's id, so repeating the request cannot create a second meeting."""
        if not self.can_schedule:
            raise GoogleDisconnected("Google Calendar is not connected. Connect Google in Settings.")
        tz = self.user.preferences.timezone
        event = {
            "id": key, "summary": title, "location": place, "description": notes,
            "start": {"dateTime": starts_at.isoformat(), "timeZone": tz},
            "end": {"dateTime": ends_at.isoformat(), "timeZone": tz},
            "attendees": [{"email": g} for g in guests],
        }
        params = {"sendUpdates": "all" if guests else "none"}
        try:
            res = self._call("POST", EVENTS, params=params, json=event, allow=(409,))
            if res.status_code == 409:
                res = self._call("GET", f"{EVENTS}/{quote(key)}")
        except httpx.TransportError as exc:
            raise ServiceUnavailable("Google Calendar is not reachable right now. Please try again.") from exc
        return res.json().get("htmlLink", "")

    def move_meeting(self, event_id: str, starts_at: datetime, ends_at: datetime) -> str:
        """Google tells the guests about the new time."""
        tz = self.user.preferences.timezone
        times = {
            "start": {"dateTime": starts_at.isoformat(), "timeZone": tz},
            "end": {"dateTime": ends_at.isoformat(), "timeZone": tz},
        }
        return self._change("PATCH", event_id, json=times).json().get("htmlLink", "")

    def cancel_meeting(self, event_id: str) -> None:
        """Takes one event out of the calendar. Of a repeating meeting, only this one time."""
        self._change("DELETE", event_id, gone_is_fine=True)

    def _change(self, method: str, event_id: str, gone_is_fine: bool = False, **request: Any) -> httpx.Response:
        if not self.can_schedule:
            raise GoogleDisconnected("Google Calendar is not connected. Connect Google in Settings.")
        url = f"{EVENTS}/{quote(event_id, safe='')}"
        try:
            res = self._call(method, url, params={"sendUpdates": "all"}, allow=(404, 410), **request)
        except httpx.TransportError as exc:
            raise ServiceUnavailable("Google Calendar didn't confirm. Look there before you try again.") from exc
        if res.status_code in (404, 410) and not gone_is_fine:
            raise AppError("That meeting is no longer in your calendar.", code="meeting_gone")
        return res

    def events(self) -> list[CalendarEvent] | None:
        """Today and the next two weeks. None when there is no calendar, or it cannot be read right now."""
        if not self.can_schedule:
            return None
        start, _ = day_bounds(self.user, local_day(self.user))
        params = {
            "timeMin": start.isoformat(), "timeMax": (start + timedelta(days=CALENDAR_DAYS)).isoformat(),
            "singleEvents": "true", "orderBy": "startTime", "maxResults": 200,
        }
        try:
            items = self._call("GET", EVENTS, params=params).json().get("items", [])
        except (AppError, httpx.TransportError) as exc:
            log.warning("google calendar could not be read: %s", type(exc).__name__)
            return None
        return [event for item in items if (event := self._event(item))]

    def _event(self, item: dict[str, Any]) -> CalendarEvent | None:
        declined = any(a.get("self") and a.get("responseStatus") == "declined" for a in item.get("attendees", []))
        if item.get("status") == "cancelled" or declined or item.get("eventType") == "workingLocation":
            return None
        begins, ends = item.get("start", {}), item.get("end", {})
        all_day = "date" in begins

        def moment(value: dict[str, str]) -> datetime:
            if all_day:
                return datetime.combine(date.fromisoformat(value["date"]), datetime.min.time(), zone(self.user))
            return datetime.fromisoformat(value["dateTime"])

        return CalendarEvent(
            title=(item.get("summary") or "Busy")[:200], place=(item.get("location") or "")[:200], all_day=all_day,
            starts_at=moment(begins).astimezone(UTC), ends_at=moment(ends).astimezone(UTC),
            id=str(item.get("id") or "")[:1024], link=join_link(item),
            mine=(item.get("organizer") or {"self": True}).get("self", False),
            guests=sum(not a.get("self") and not a.get("resource") for a in item.get("attendees", [])),
        )

    # --- requests --------------------------------------------------------------------------------------------

    def _call(self, method: str, url: str, allow: tuple[int, ...] = (), **request: Any) -> httpx.Response:
        for fresh in (False, True):
            headers = {"Authorization": f"Bearer {self._token(fresh)}"}
            res = get_http().request(method, url, headers=headers, **request)
            if res.status_code != 401:
                break
        if res.is_success or res.status_code in allow:
            return res
        reason = _reason(res)
        log.warning("google refused: %s %s", res.status_code, reason)
        if res.status_code == 401:
            self._forget()
            raise GoogleDisconnected("Your Google connection has ended. Connect it again in Settings.")
        if "accessNotConfigured" in reason or "SERVICE_DISABLED" in reason:
            name = "Gmail API" if url == SEND else "Google Calendar API"
            raise AppError(f"Turn on the {name} in your Google Cloud project, then try again.", code="google_api_off")
        if res.status_code >= 500 or res.status_code == 429:
            raise ServiceUnavailable("Google is busy right now. Please try again in a moment.")
        raise AppError("Google did not accept this. Check the address and try again.", code="google_refused")

    def _token(self, fresh: bool = False) -> str:
        account = self.account
        if account is None:
            raise GoogleDisconnected("Google is not connected. Connect it in Settings.")
        token, expiry = _access.get(str(account.id), ("", 0.0))
        if token and expiry > time.time() and not fresh:
            return token
        s = get_settings()
        try:
            refresh = _box().decrypt(account.refresh_token.encode()).decode()
        except InvalidToken:  # JWT_SECRET_KEY has changed since
            self._forget()
            raise GoogleDisconnected("Your Google connection has ended. Connect it again in Settings.") from None
        res = self._post(TOKEN, data={
            "grant_type": "refresh_token", "refresh_token": refresh,
            "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        })
        if res.status_code == 400 and "invalid_grant" in _reason(res):
            self._forget()
            raise GoogleDisconnected("Your Google connection has ended. Connect it again in Settings.")
        if res.status_code != 200:
            log.warning("google token refresh failed: %s", _reason(res))
            raise ServiceUnavailable("Google is not available right now. Please try again.")
        data = res.json()
        _access[str(account.id)] = (data["access_token"], time.time() + data.get("expires_in", 3600) - 60)
        return data["access_token"]

    def _forget(self) -> None:
        """In its own transaction, because the caller's is rolled back when an action fails."""
        account = self._account
        if account is None:
            return
        _access.pop(str(account.id), None)
        with new_session() as session:
            session.execute(delete(GoogleAccount).where(GoogleAccount.id == account.id))
            session.commit()
        self._account = None

    @staticmethod
    def _post(url: str, data: dict[str, str]) -> httpx.Response:
        try:
            return get_http().post(url, data=data)
        except httpx.TransportError as exc:
            raise ServiceUnavailable("Google is not reachable right now. Please try again.") from exc


def merge(first: list[CalendarEvent] | None, second: list[CalendarEvent] | None) -> list[CalendarEvent] | None:
    """The phone usually shows the same Google calendar, so the same meeting can arrive twice."""
    if first is None or second is None:
        return second if first is None else first
    return list({(e.title, e.starts_at, e.ends_at): e for e in [*first, *second]}.values())


def join_link(item: dict[str, Any]) -> str:
    """The address of the video call: Google's own field first, then what somebody pasted into the event."""
    entries = (item.get("conferenceData") or {}).get("entryPoints") or []
    known = [item.get("hangoutLink"), *(e.get("uri") for e in entries if e.get("entryPointType") == "video")]
    written = unescape(f"{item.get('location') or ''} {item.get('description') or ''}")
    for link in [*known, *_CALL.findall(written)]:
        if link and link.startswith("https://") and len(link) <= 2000 and link.isprintable() and " " not in link:
            return link
    return ""


def _reason(res: httpx.Response) -> str:
    """The error part of Google's answer. It never contains tokens."""
    try:
        error = res.json().get("error", "")
    except ValueError:
        return f"http {res.status_code}"
    return str(error)[:400]
