"""Thin Celery wrappers around services. One user's failure never stops the others."""

import logging
import uuid
from collections.abc import Callable, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import new_session
from app.models import FocusSession, Recording, User, UserPreference
from app.models.enums import FocusStatus
from app.services.focus.service import FocusService
from app.services.notifications.service import NotificationService, users_to_remind, users_with_due_blocks
from app.services.recordings.service import RecordingService, unfinished
from app.services.sarvam.client import get_sarvam
from app.workers.celery_app import celery_app

log = logging.getLogger("doit.jobs")


def _for_each(user_ids: Iterable[uuid.UUID], action: Callable[[Session, User], None]) -> None:
    for user_id in user_ids:
        with new_session() as db:
            try:
                if user := db.get(User, user_id):
                    action(db, user)
            except Exception:
                log.exception("job failed for user", extra={"ctx": {"user_id": str(user_id)}})


@celery_app.task
def watch_schedules() -> None:
    with new_session() as db:
        asked, due = users_to_remind(db), users_with_due_blocks(db)
        focusing = db.scalars(select(FocusSession.user_id).where(FocusSession.status == FocusStatus.active)).all()

    def close(db: Session, user: User) -> None:
        service = FocusService(db, user)
        session = service.active()
        if session and service.close_forgotten():
            NotificationService(db, user).focus_overrun(session.id, session.task_title)

    _for_each(asked, lambda db, user: NotificationService(db, user).check_asked())
    _for_each(due, lambda db, user: NotificationService(db, user).check_schedule())
    _for_each(focusing, close)


@celery_app.task
def accountability() -> None:
    with new_session() as db:
        wanted = select(UserPreference.user_id).where(UserPreference.reminders_enabled.is_(True))
        users = db.scalars(wanted).all()

    def check(db: Session, user: User) -> None:
        service = NotificationService(db, user)
        service.check_deadlines()
        service.check_promises()
        service.check_ins()

    _for_each(users, check)


@celery_app.task(time_limit=300)
def write_minutes() -> None:
    """Every few seconds: collect finished transcripts and write their minutes."""
    with new_session() as db:
        waiting = unfinished(db)
    for recording_id in waiting:
        with new_session() as db:
            try:
                if (recording := db.get(Recording, recording_id)) and (user := db.get(User, recording.user_id)):
                    RecordingService(db, user, get_sarvam()).advance(recording)
            except Exception:
                log.exception("minutes failed", extra={"ctx": {"recording_id": str(recording_id)}})
