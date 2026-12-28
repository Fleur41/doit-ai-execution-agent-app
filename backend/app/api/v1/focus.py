import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, Db, Limit, Offset
from app.schemas.common import Page
from app.schemas.focus import BreakIn, FocusFinish, FocusOut, FocusStart, InterruptionIn
from app.services.focus.service import FocusService

router = APIRouter(prefix="/focus", tags=["focus"])


@router.get("/active", response_model=FocusOut | None)
def active(db: Db, user: CurrentUser):
    return FocusService(db, user).active()


@router.get("/sessions", response_model=Page[FocusOut])
def history(db: Db, user: CurrentUser, limit: Limit = 20, offset: Offset = 0):
    items, total = FocusService(db, user).history(limit, offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/sessions", response_model=FocusOut, status_code=201)
def start(data: FocusStart, db: Db, user: CurrentUser):
    return FocusService(db, user).start(data)


@router.post("/sessions/{session_id}/pause", response_model=FocusOut)
def pause(session_id: uuid.UUID, db: Db, user: CurrentUser):
    return FocusService(db, user).pause(session_id)


@router.post("/sessions/{session_id}/resume", response_model=FocusOut)
def resume(session_id: uuid.UUID, db: Db, user: CurrentUser):
    return FocusService(db, user).resume(session_id)


@router.post("/sessions/{session_id}/interruptions", response_model=FocusOut)
def interrupt(session_id: uuid.UUID, data: InterruptionIn, db: Db, user: CurrentUser):
    return FocusService(db, user).interrupt(session_id, data.reason)


@router.post("/sessions/{session_id}/restart", response_model=FocusOut)
def restart(session_id: uuid.UUID, db: Db, user: CurrentUser):
    return FocusService(db, user).restart(session_id)


@router.post("/sessions/{session_id}/break", response_model=FocusOut)
def rested(session_id: uuid.UUID, data: BreakIn, db: Db, user: CurrentUser):
    """How long the break after a session was. Sent when it ends or is skipped."""
    return FocusService(db, user).rested(session_id, data.seconds)


@router.post("/sessions/{session_id}/finish", response_model=FocusOut)
def finish(session_id: uuid.UUID, data: FocusFinish, db: Db, user: CurrentUser):
    return FocusService(db, user).finish(session_id, data)
