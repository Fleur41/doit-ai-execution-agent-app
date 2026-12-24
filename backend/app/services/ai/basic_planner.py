"""Rule-based stand-in for when Sarvam is unreachable. English only and deliberately simple."""

import re

from app.schemas.planner import TaskDraft

NUMBERS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
}
_AMOUNT = r"(\d+(?:\.\d+)?|" + "|".join(NUMBERS) + r")"
_HOURS = re.compile(rf"\b{_AMOUNT}(?:\s+and\s+a\s+half)?[\s-]*(?:hours?|hrs?|h)\b", re.I)
_MINUTES = re.compile(r"\b(\d+)[\s-]*(?:minutes?|mins?|m)\b", re.I)
_HALF_HOUR = re.compile(r"\bhalf an hour\b", re.I)
_WINDOW = re.compile(
    r"\b(?:i\s+have|i've\s+got|i\s+only\s+have|in)\s+(?:only\s+|about\s+|just\s+)?"
    rf"(?:{_AMOUNT}(?:\s+and\s+a\s+half)?[\s-]*(?:hours?|hrs?|minutes?|mins?)|half an hour)"
    r"(?:\s+(?:today|tonight|now|left|free|available))*",
    re.I,
)
_LEAD = re.compile(
    r"^(?:(?:so|and|then|also|please|today|hi|hello|help me(?: to)?|i\s+(?:need|have|want|would like)\s+to|"
    r"i\s+(?:must|should)|to)\s+)+",
    re.I,
)
_ESTIMATES = [
    (r"\b(call|email|message|text|book|pay|reply)\b", 15),
    (r"\b(exercise|workout|gym|run|clean|shop|update|edit|review)\b", 45),
    (r"\b(prepare|study|learn|write|build|apply|revise|practi[cs]e)\b", 60),
]


def parse_minutes(text: str) -> int | None:
    if _HALF_HOUR.search(text) and not _HOURS.search(_HALF_HOUR.sub("", text)):
        return 30
    total = 0.0
    if m := _HOURS.search(text):
        amount = m.group(1).lower()
        total += (NUMBERS[amount] if amount in NUMBERS else float(amount)) * 60
        if "half" in m.group(0).lower():
            total += 30
    if m := _MINUTES.search(text):
        total += int(m.group(1))
    return int(min(total, 960)) if total >= 10 else None


def basic_drafts(text: str, available: int | None) -> list[TaskDraft]:
    body = _WINDOW.sub(".", text)
    parts = re.split(r"[,.;\n!?]+|\band\b(?!\s+a\s+half)", body, flags=re.I)
    titles: list[str] = []
    for part in parts:
        title = _LEAD.sub("", part.strip()).strip(" -")
        title = re.sub(r"\s+(today|tonight|now)$", "", title, flags=re.I)
        if len(title) >= 3 and title.lower() not in {t.lower() for t in titles}:
            titles.append(title[0].upper() + title[1:200])
    titles = titles[:12]
    minutes = [next((m for rx, m in _ESTIMATES if re.search(rx, t, re.I)), 30) for t in titles]
    if available and sum(minutes) * 1.2 > available:  # leave a sixth of the time for breaks
        scale = available / (sum(minutes) * 1.2)
        minutes = [max(10, int(m * scale) // 5 * 5) for m in minutes]
    return [
        TaskDraft(ref=f"t{i}", title=t, estimated_minutes=m)
        for i, (t, m) in enumerate(zip(titles, minutes, strict=True), 1)
    ]
