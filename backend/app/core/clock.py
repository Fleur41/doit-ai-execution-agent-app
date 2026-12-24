import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.models import User

_UTC_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)")


def utcnow() -> datetime:
    return datetime.now(UTC)


def zone(user: User) -> ZoneInfo:
    return ZoneInfo(user.preferences.timezone)


def local_day(user: User, moment: datetime | None = None) -> date:
    return (moment or utcnow()).astimezone(zone(user)).date()


def day_bounds(user: User, day: date) -> tuple[datetime, datetime]:
    """UTC start and end of the user's local day (23 to 25 hours long around DST changes)."""
    tz = zone(user)
    start = datetime.combine(day, time(), tz).astimezone(UTC)
    return start, datetime.combine(day + timedelta(days=1), time(), tz).astimezone(UTC)


def localize(value: Any, tz: ZoneInfo) -> Any:
    """Rewrite UTC timestamps inside JSON data as local ones, so the model quotes the times the user sees."""
    if isinstance(value, dict):
        return {k: localize(v, tz) for k, v in value.items()}
    if isinstance(value, list):
        return [localize(v, tz) for v in value]
    if isinstance(value, str) and _UTC_TIMESTAMP.fullmatch(value):
        return datetime.fromisoformat(value).astimezone(tz).isoformat(timespec="minutes")
    return value


def round_up(moment: datetime, minutes: int = 5) -> datetime:
    base = moment.replace(second=0, microsecond=0)
    if base < moment:
        base += timedelta(minutes=1)
    return base + timedelta(minutes=-base.minute % minutes)
