import re

from sqlalchemy.orm import Session

from app.agents.prompts import TRANSLATE_PROMPT
from app.core.clock import local_day, utcnow, zone
from app.core.errors import AppError
from app.models import User
from app.models.enums import BlockKind, BlockStatus
from app.services.planner.service import PlannerService
from app.services.productivity.service import ProductivityService
from app.services.sarvam.client import AIUnavailable, SarvamService

MAX_AUDIO_BYTES = 8 * 1024 * 1024
AUDIO_TYPE = re.compile(r"^(audio/(webm|ogg|mp4|mpeg|wav|x-wav|wave|aac|x-m4a|flac)|video/webm)\s*(;|$)", re.I)


class VoiceService:
    def __init__(self, sarvam: SarvamService):
        self.sarvam = sarvam

    def transcribe(self, audio: bytes, mime: str) -> tuple[str, str | None]:
        if not AUDIO_TYPE.match(mime):
            raise AppError("This audio format is not supported.", code="unsupported_audio")
        if len(audio) > MAX_AUDIO_BYTES:
            raise AppError("That recording is too large. Keep it under 30 seconds.", code="audio_too_large")
        text, language = self.sarvam.transcribe(audio, mime.replace("video/", "audio/"))
        if not text:
            raise AppError("I didn't catch any speech. Please try again.", code="no_speech")
        return text, language

    def briefing(self, db: Session, user: User) -> tuple[str, str]:
        """A spoken progress update. The facts come from the database; the model only translates them."""
        text, language = compose_briefing(db, user), user.preferences.language
        if language == "en-IN":
            return text, language
        prompt = TRANSLATE_PROMPT.format(language=language)
        try:
            messages = [{"role": "system", "content": prompt}, {"role": "user", "content": text}]
            return self.sarvam.chat(messages).text, language
        except AIUnavailable:
            return text, "en-IN"


def compose_briefing(db: Session, user: User) -> str:
    planner = PlannerService(db, user)
    planner.detect_missed()
    today = ProductivityService(db, user).summary(days=1)
    done, planned, focus = (today["today"][k] for k in ("tasks_completed", "tasks_planned", "focus_minutes"))
    parts = [f"Hi {user.full_name.split()[0]}."]
    if planned:
        parts.append(f"You've finished {done} of {planned} task{'s' if planned != 1 else ''} today.")
    else:
        parts.append("You don't have a plan for today yet.")
    if focus:
        parts.append(f"That's {focus} minute{'s' if focus != 1 else ''} of focused work.")
    plan, now = planner.active(local_day(user)), utcnow()
    upcoming = [
        b for b in (plan.blocks if plan else [])
        if b.kind == BlockKind.task and b.status == BlockStatus.scheduled and b.ends_at > now
    ]
    if upcoming:
        first = upcoming[0]
        at = first.starts_at.astimezone(zone(user)).strftime("%-I:%M %p")
        parts.append(f"Right now it's time for {first.title}." if first.starts_at <= now
                     else f"Next is {first.title} at {at}.")
    if missed := list(dict.fromkeys(b.title for b in planner.unrecovered())):
        what = missed[0] if len(missed) == 1 else f"{len(missed)} tasks"
        parts.append(f"{what} slipped, and I can find a new time whenever you're ready.")
    elif planned and done >= planned:
        parts.append("Everything on your plan is done. Nice work.")
    return " ".join(parts)
