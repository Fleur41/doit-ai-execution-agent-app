"""Fixed-window rate limiting in Redis. Fails open: a Redis outage must not lock users out."""

import hashlib
import logging
import time
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.core.errors import RateLimited

log = logging.getLogger("doit.ratelimit")


@lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=1)


def hit(bucket: str, subject: str, limit: int, window_seconds: int = 60) -> None:
    digest = hashlib.sha256(subject.encode()).hexdigest()[:24]
    key = f"rl:{bucket}:{digest}:{int(time.time() // window_seconds)}"
    try:
        pipe = get_redis().pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        count = pipe.execute()[0]
    except redis.RedisError:
        log.warning("rate limiter unavailable, allowing request")
        return
    if count > limit:
        raise RateLimited("Too many requests. Please wait a moment and try again.")
