import logging

import redis
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import Db
from app.core.config import get_settings
from app.core.rate_limit import get_redis

router = APIRouter(tags=["system"])
log = logging.getLogger("doit.health")


@router.get("/health/ready")
def ready(db: Db):
    checks = {"database": True, "redis": True}
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        log.exception("database not ready")
        checks["database"] = False
    try:
        get_redis().ping()
    except redis.RedisError:
        checks["redis"] = False
    return JSONResponse(checks, status_code=200 if all(checks.values()) else 503)


@router.get("/system/status")
def status():
    """Lets the UI say up front whether Sarvam is configured. Never returns the key itself."""
    s = get_settings()
    return {
        "ai_enabled": bool(s.sarvam_api_key),
        "models": {"chat": s.sarvam_chat_model, "stt": s.sarvam_stt_model, "tts": s.sarvam_tts_model},
    }
