"""From a recorded meeting to its minutes. Sarvam transcribes in the background; the worker picks up the result."""

import json
import logging
import re
import shutil
import tempfile
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.prompts import MINUTES_PROMPT
from app.core.clock import utcnow, zone
from app.core.errors import AppError
from app.models import Recording, User
from app.models.enums import RecordingStatus, ReminderKind
from app.repositories.base import get_owned
from app.services.ai.promises import with_names
from app.services.notifications.service import NotificationService
from app.services.recordings.speakers import rename, rename_everywhere
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.recordings")

MAX_BYTES = 120 * 1024 * 1024
# What phones, browsers and voice recorders call a format, and the ending that Sarvam knows it by.
FORMATS = {
    "webm": "webm", "ogg": "ogg", "opus": "opus", "mp4": "m4a", "m4a": "m4a", "mpeg": "mp3", "mp3": "mp3",
    "wav": "wav", "wave": "wav", "vnd.wave": "wav", "aac": "aac", "aac-adts": "aac", "flac": "flac", "amr": "amr",
}
MAX_SECONDS = 2 * 3600  # Sarvam's limit for one file
MAX_TRANSCRIPT = 240_000
CLAIM = timedelta(minutes=6)  # longer than the worker's time limit
GIVE_UP = timedelta(hours=3)
MIN_WORDS = 6  # different ones
TOO_QUIET = (
    "Hardly any speech was heard in this recording. Start recording before people speak, and keep the microphone close."
)


def ending(mime: str, name: str) -> str | None:
    """The file ending for this audio, or None if it is something else. Not every browser knows the type of a file."""
    family, _, kind = mime.split(";")[0].strip().lower().partition("/")
    if family == "audio" or (family, kind) == ("video", "webm"):
        return FORMATS.get(kind.removeprefix("x-"))
    if mime in ("", "application/octet-stream", "application/ogg"):
        return FORMATS.get(Path(name).suffix.lower().removeprefix("."))
    return None


def default_title(started_at: datetime, user: User) -> str:
    return f"Meeting on {started_at.astimezone(zone(user)):%d %B}"


class RecordingService:
    def __init__(self, db: Session, user: User, sarvam: SarvamService):
        self.db, self.user, self.sarvam = db, user, sarvam

    def list(self, limit: int = 30) -> Sequence[Recording]:
        mine = select(Recording).where(Recording.user_id == self.user.id)
        return self.db.scalars(mine.order_by(Recording.started_at.desc()).limit(limit)).all()

    def get(self, recording_id: uuid.UUID) -> Recording:
        return get_owned(self.db, Recording, self.user.id, recording_id)

    def delete(self, recording_id: uuid.UUID) -> None:
        self.db.delete(self.get(recording_id))
        self.db.commit()

    def edit(self, recording_id: uuid.UUID, title: str | None, minutes: str | None) -> Recording:
        """The user's own corrections. What was said stays as it is, and so do the first minutes, to compare them."""
        recording = self.get(recording_id)
        if recording.status != RecordingStatus.ready:
            raise AppError("The minutes are not ready yet.", code="not_ready")
        if minutes and recording.drafted is None:
            recording.drafted = recording.minutes
        recording.title, recording.minutes = title or recording.title, minutes or recording.minutes
        self.db.commit()
        return recording

    def name_speaker(self, recording_id: uuid.UUID, speaker: str, name: str) -> Recording:
        """Gives a speaker their real name. With the name of another speaker, the two become one person."""
        recording = self.get(recording_id)
        self.db.refresh(recording, with_for_update=True)  # two names given at once must both be kept
        if recording.status != RecordingStatus.ready:
            raise AppError("The minutes are not ready yet.", code="not_ready")
        name = " ".join(name.split())
        if not name or ":" in name or name.casefold().startswith("speaker"):
            raise AppError("Please type the person's name, without a colon.", code="bad_name")
        names = [s.name for s in recording.speakers]
        if speaker not in names:
            raise AppError("That speaker has another name by now. Please open the meeting again.", code="no_speaker")
        name = next((n for n in names if n != speaker and n.casefold() == name.casefold()), name)
        recording.transcript = rename(recording.transcript, speaker, name)
        recording.minutes = rename_everywhere(recording.minutes, speaker, name)
        if recording.drafted is not None:  # or the name would look like a correction
            recording.drafted = rename_everywhere(recording.drafted, speaker, name)
        self.db.commit()
        return recording

    def add(
        self, audio: BinaryIO, mime: str, size: int, client_id: uuid.UUID, title: str, started_at: datetime,
        seconds: int, name: str = "",
    ) -> Recording:
        if earlier := self._by_client(client_id):
            return earlier
        kind = ending(mime, name)
        if kind is None:
            raise AppError("This audio format is not supported.", code="unsupported_audio")
        if size > MAX_BYTES or seconds > MAX_SECONDS:
            raise AppError("That recording is too long. The limit is two hours.", code="audio_too_large")
        self.db.commit()  # never hold a transaction open during the upload
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / f"meeting.{kind}"
            with path.open("wb") as copy:
                shutil.copyfileobj(audio, copy)
            job_id = self.sarvam.start_transcript(str(path))
        recording = Recording(
            user_id=self.user.id, client_id=client_id,
            title=title.strip()[:200] or default_title(started_at, self.user), started_at=started_at,
            seconds=seconds, status=RecordingStatus.processing, job_id=job_id,
        )
        self.db.add(recording)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return self._by_client(client_id)  # type: ignore[return-value]
        return recording

    def _by_client(self, client_id: uuid.UUID) -> Recording | None:
        return self.db.scalar(
            select(Recording).where(Recording.user_id == self.user.id, Recording.client_id == client_id)
        )

    # --- run by the worker -----------------------------------------------------------------------------------

    def advance(self, recording: Recording) -> None:
        """Take the next step, if there is one. A failure at Sarvam is tried again at the next run."""
        now = utcnow()
        free = or_(Recording.claimed_at.is_(None), Recording.claimed_at < now - CLAIM)
        claim = update(Recording).where(
            Recording.id == recording.id, Recording.status == RecordingStatus.processing, free
        )
        if self.db.scalar(claim.values(claimed_at=now).returning(Recording.id)) is None:
            return
        self.db.commit()
        try:
            self._step(recording)
        except AIUnavailable as exc:
            log.warning("minutes postponed: %s", exc.message)
            self.db.rollback()
        if recording.status == RecordingStatus.processing and now - recording.created_at > GIVE_UP:
            self._fail(recording, "The minutes could not be written. Please record again.")
        recording.claimed_at = None
        self.db.commit()
        if recording.status == RecordingStatus.ready:
            NotificationService(self.db, self.user).send(
                ReminderKind.minutes, f"minutes:{recording.id}", f"Minutes ready: {recording.title}",
                "Read them and choose who gets them.",
            )

    def _step(self, recording: Recording) -> None:
        if not recording.transcript:
            try:
                transcript = self.sarvam.transcript(recording.job_id)
            except AIUnavailable:
                raise
            except AppError as exc:
                return self._fail(recording, exc.message)
            if transcript is None:
                return None
            if not transcript:
                return self._fail(recording, "No speech was heard in this recording.")
            said = {w.strip(".,?!।").casefold() for w in re.sub(r"(?m)^Speaker \d+:", "", transcript).split()}
            if len(said) < MIN_WORDS:  # background noise is written down as a few stray words
                return self._fail(recording, TOO_QUIET)
            recording.transcript = with_names(self.sarvam, transcript, self.user)[:MAX_TRANSCRIPT]
            self.db.commit()
        about = {
            "title": recording.title,
            "date": f"{recording.started_at.astimezone(zone(self.user)):%A, %d %B %Y}",
            "transcript": recording.transcript,
        }
        messages = [
            {"role": "system", "content": MINUTES_PROMPT.format(language=self.user.preferences.language)},
            {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
        ]
        self.db.commit()
        # Measured on sarvam-105b: reasoning took 30 seconds instead of one, was often cut short, and read no better.
        recording.minutes = self.sarvam.chat(messages, max_tokens=8192, reason=False).text
        recording.status = RecordingStatus.ready
        return None

    @staticmethod
    def _fail(recording: Recording, reason: str) -> None:
        recording.status, recording.error = RecordingStatus.failed, reason[:300]


def unfinished(db: Session) -> Sequence[uuid.UUID]:
    return db.scalars(select(Recording.id).where(Recording.status == RecordingStatus.processing)).all()
