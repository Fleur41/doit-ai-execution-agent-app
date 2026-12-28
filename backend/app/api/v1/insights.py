import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, Db, Limit, Offset
from app.core.clock import utcnow
from app.core.errors import AppError
from app.schemas.common import ApiModel, AwareDatetime, Page, StrictInput
from app.services.notifications.service import NotificationService
from app.services.productivity.service import ProductivityService

router = APIRouter(tags=["insights"])


class ReminderOut(ApiModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    task_id: uuid.UUID | None
    created_at: datetime
    read_at: datetime | None


class ReminderPage(Page[ReminderOut]):
    unread: int


@router.get("/analytics/summary")
def summary(db: Db, user: CurrentUser, days: Annotated[int, Query(ge=1, le=90)] = 7):
    return ProductivityService(db, user).summary(days)


@router.get("/reminders", response_model=ReminderPage)
def reminders(db: Db, user: CurrentUser, limit: Limit = 20, offset: Offset = 0):
    items, total, unread = NotificationService(db, user).list(limit, offset)
    return {"items": items, "total": total, "unread": unread, "limit": limit, "offset": offset}


class SnoozeIn(StrictInput):
    until: AwareDatetime


@router.post("/reminders/{reminder_id}/snooze", status_code=204)
def snooze(reminder_id: uuid.UUID, data: SnoozeIn, db: Db, user: CurrentUser):
    if not utcnow() < data.until < utcnow() + timedelta(days=31):
        raise AppError("Choose a time within the next month.", code="bad_time")
    NotificationService(db, user).snooze(reminder_id, data.until)


@router.delete("/reminders/{reminder_id}", status_code=204)
def dismiss(reminder_id: uuid.UUID, db: Db, user: CurrentUser):
    NotificationService(db, user).dismiss(reminder_id)


@router.post("/reminders/read", status_code=204)
def read_all(db: Db, user: CurrentUser):
    NotificationService(db, user).mark_all_read()
