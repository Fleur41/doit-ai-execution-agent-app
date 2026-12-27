import os
import time
from types import SimpleNamespace

# Tests need a real PostgreSQL (partial indexes, JSONB, row locks). See `make test`.
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-long-enough-123"
os.environ["SARVAM_API_KEY"] = ""
if not os.environ["DATABASE_URL"].endswith("_test"):
    raise RuntimeError("Refusing to run tests against a database whose name does not end in _test")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.rate_limit import get_redis
from app.db.base import Base
from app.db.session import get_engine, new_session
from app.main import app
from app.services.sarvam.client import get_sarvam
from app.tests.fakes import FakeSarvam

PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")  # tests exercise the real migrations


@pytest.fixture(autouse=True)
def _clean():
    yield
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {names} CASCADE"))
    get_redis().flushdb()


@pytest.fixture
def db():
    with new_session() as session:
        yield session


@pytest.fixture
def make_client():
    """Factory returning a signed-in client per user, for ownership tests."""

    def _make(email: str = "asha@example.com", timezone: str = "UTC") -> TestClient:
        client = TestClient(app, raise_server_exceptions=False)
        res = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": PASSWORD, "full_name": "Asha Rao", "timezone": timezone},
        )
        assert res.status_code == 201, res.text
        client.headers["Authorization"] = f"Bearer {res.json()['access_token']}"
        client.user_id = res.json()["user"]["id"]  # type: ignore[attr-defined]
        return client

    return _make


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def sarvam():
    fake = FakeSarvam()
    service = fake.service()
    app.dependency_overrides[get_sarvam] = lambda: service
    yield fake
    app.dependency_overrides.pop(get_sarvam)


@pytest.fixture
def add_task(client):
    def _add(title: str = "Update CV", **fields) -> dict:
        res = client.post("/api/v1/tasks", json={"title": title, **fields})
        assert res.status_code == 201, res.text
        return res.json()

    return _add


@pytest.fixture
def still_clock(monkeypatch):
    """Attempts are counted per stretch of time. The next one must not begin in the middle of a test."""
    now = time.time()
    monkeypatch.setattr("app.core.rate_limit.time", SimpleNamespace(time=lambda: now))
