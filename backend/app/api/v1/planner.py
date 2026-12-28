import uuid
from datetime import date, timedelta

from fastapi import APIRouter

from app.api.deps import CurrentUser, Db
from app.core.clock import local_day
from app.core.errors import AppError
from app.schemas.planner import (
    BusyTime,
    DayMark,
    PlanDay,
    PlanOut,
    PlanRequest,
    RecoverRequest,
    Review,
    ReviewRequest,
    WeekDay,
    WeekPlan,
)
from app.services.google.client import GoogleService
from app.services.planner.review import ReviewService
from app.services.planner.service import PlannerService

router = APIRouter(prefix="/planner", tags=["planner"])


def _busy(db: Db, user: CurrentUser, from_phone: list[BusyTime]) -> list[BusyTime]:
    events = GoogleService(db, user).events() or []
    return from_phone + [BusyTime(starts_at=e.starts_at, ends_at=e.ends_at) for e in events if not e.all_day]


@router.get("/day", response_model=PlanDay)
def get_day(db: Db, user: CurrentUser, day: date | None = None):
    return PlannerService(db, user).day(day or local_day(user))


@router.get("/days", response_model=list[DayMark])
def get_days(start: date, end: date, db: Db, user: CurrentUser):
    """For a calendar: the days from `start` to `end`, both included, that have something on them."""
    if not timedelta(0) <= end - start <= timedelta(days=62):
        raise AppError("Ask for at most two months at a time.", code="bad_range")
    return PlannerService(db, user).marks(start, end)


@router.get("/week", response_model=list[WeekDay])
def get_week(start: date, db: Db, user: CurrentUser):
    """Seven days from `start`, with everything planned and due on each."""
    if not 2000 <= start.year <= 2200:
        raise AppError("Choose another week.", code="bad_range")
    return PlannerService(db, user).week(start)


@router.post("/proposals", response_model=PlanOut, status_code=201)
def propose(data: PlanRequest, db: Db, user: CurrentUser):
    planner = PlannerService(db, user, _busy(db, user, data.busy))
    return planner.propose(data.task_ids, data.available_minutes, data.start_at)


@router.post("/recover", response_model=PlanOut, status_code=201)
def recover(data: RecoverRequest, db: Db, user: CurrentUser):
    return PlannerService(db, user, _busy(db, user, data.busy)).recover(data.available_minutes)


@router.post("/review", response_model=Review)
def review(data: ReviewRequest, db: Db, user: CurrentUser):
    """Looks back at the last seven days and suggests a plan for the coming ones. Changes nothing."""
    return ReviewService(db, user, _busy(db, user, data.busy)).week(data.weekend, data.leave_out)


@router.post("/week", response_model=list[PlanOut], status_code=201)
def plan_week(data: WeekPlan, db: Db, user: CurrentUser):
    return ReviewService(db, user, _busy(db, user, data.busy)).plan(data.days, data.task_ids)


@router.post("/plans/{plan_id}/approve", response_model=PlanOut)
def approve(plan_id: uuid.UUID, db: Db, user: CurrentUser):
    return PlannerService(db, user).approve(plan_id)


@router.post("/plans/{plan_id}/reject", response_model=PlanOut)
def reject(plan_id: uuid.UUID, db: Db, user: CurrentUser):
    return PlannerService(db, user).reject(plan_id)


@router.post("/blocks/{block_id}/missed", status_code=204)
def mark_missed(block_id: uuid.UUID, db: Db, user: CurrentUser):
    PlannerService(db, user).mark_missed(block_id)
