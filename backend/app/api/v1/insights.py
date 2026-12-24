import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, Db, Limit, Offset
from app.schemas.common import ApiModel, Page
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


@router.post("/reminders/read", status_code=204)
def read_all(db: Db, user: CurrentUser):
    NotificationService(db, user).mark_all_read()
