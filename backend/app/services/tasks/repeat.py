"""When a repeating task comes back. Pure functions: no database and no clock.

A rule is "daily", "monthly:31" (the day of the month, or the last one in a shorter month), days such as "mon,thu", or
"weeks:2" for every second week, counted from the deadline."""

import re
from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LONG = dict(zip(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"), DAYS, strict=True))
FORTNIGHT = ("biweekly", "fortnightly", "everytwoweeks", "everyotherweek", "everysecondweek")
MOST_WEEKS = 12
SHORT = {"weekdays": DAYS[:5], "weekends": DAYS[5:]}


def clean(value: object) -> str | None:
    """One way to write each rule. "weekly" and "monthly" get their day from the deadline, in `settle`."""
    text = ",".join(map(str, value)) if isinstance(value, list) else str(value or "")
    text = re.sub(r"\s+", "", text.lower())
    if text in ("", "none", "never", "null", "once", "no", "off"):  # the model does not always send a real null
        return None
    if text in ("daily", "weekly", "monthly"):
        return text
    if text in FORTNIGHT:
        return "weeks:2"
    if match := re.fullmatch(r"weeks:(\d{1,2})|(?:every)?(\d{1,2})weeks?", text):
        weeks = int(match[1] or match[2])
        if 1 <= weeks <= MOST_WEEKS:
            return "weekly" if weeks == 1 else f"weeks:{weeks}"
    if match := re.fullmatch(r"monthly:(\d{1,2})", text):
        if 1 <= int(match[1]) <= 31:
            return f"monthly:{int(match[1])}"
    names = SHORT.get(text) or {LONG.get(name, name) for name in text.split(",")}
    if set(names) <= set(DAYS):
        return "daily" if len(names) == 7 else ",".join(d for d in DAYS if d in names)
    raise ValueError('must be "daily", "weekdays", "weekly", "weeks:2", "monthly" or days such as "mon,thu"')


def settle(
    rule: str | None, deadline: datetime | None, now: datetime, tz: ZoneInfo, at: time
) -> tuple[str | None, datetime | None]:
    """The complete rule, and the first deadline when none was given: the next fitting day, at the time `at`."""
    if rule is None:
        return None, deadline
    if deadline is None:
        today = now.astimezone(tz).date()
        rule = {"weekly": DAYS[today.weekday()], "monthly": f"monthly:{today.day}"}.get(rule, rule)
        any_day = "daily" if rule.startswith("weeks") else rule
        return rule, _first(any_day, today - timedelta(days=1), at, now, tz)
    due = deadline.astimezone(tz).date()
    if rule == "weekly":
        return DAYS[due.weekday()], deadline
    if rule.startswith("monthly") and (rule == "monthly" or _in_month(rule, due) != due):
        return f"monthly:{due.day}", deadline  # moved to another day, which counts from now on
    return rule, deadline


def following(rule: str, deadline: datetime, now: datetime, tz: ZoneInfo) -> datetime:
    """The next one that is still to come, so that nothing piles up while somebody is away."""
    due = deadline.astimezone(tz)
    if rule.startswith("weeks"):
        return _first(rule, due.date(), due.time(), now, tz)  # step by step, or it would slip into the week between
    yesterday = now.astimezone(tz).date() - timedelta(days=1)
    return _first(rule, max(due.date(), yesterday), due.time(), now, tz)


def _first(rule: str, after: date, at: time, now: datetime, tz: ZoneInfo) -> datetime:
    while True:
        after = _next_day(rule, after)
        moment = datetime.combine(after, at.replace(tzinfo=None), tz).astimezone(UTC)
        if moment > now:
            return moment


def _next_day(rule: str, after: date) -> date:
    if rule.startswith("monthly"):
        day = _in_month(rule, after)
        return day if day > after else _in_month(rule, after.replace(day=1) + timedelta(days=32))
    if rule.startswith("weeks"):
        return after + timedelta(weeks=int(rule.partition(":")[2]))
    day = after + timedelta(days=1)
    while rule != "daily" and DAYS[day.weekday()] not in rule:
        day += timedelta(days=1)
    return day


def _in_month(rule: str, month: date) -> date:
    wanted = int(rule.partition(":")[2])
    return month.replace(day=min(wanted, monthrange(month.year, month.month)[1]))
