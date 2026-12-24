from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models import User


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


def round_up(moment: datetime, minutes: int = 5) -> datetime:
    base = moment.replace(second=0, microsecond=0)
    if base < moment:
        base += timedelta(minutes=1)
    return base + timedelta(minutes=-base.minute % minutes)
