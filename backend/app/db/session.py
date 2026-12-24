from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)


def new_session() -> Session:
    return sessionmaker(get_engine(), expire_on_commit=False)()


def get_db() -> Iterator[Session]:
    """One session per request. Services commit; anything uncommitted is rolled back on close."""
    with new_session() as db:
        yield db
