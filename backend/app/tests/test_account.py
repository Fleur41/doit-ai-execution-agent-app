import uuid

import pytest
from sqlalchemy import func, select

from app.db.base import Base
from app.models import Commitment, Conversation, GoogleAccount, Message, Recording, User
from app.services.google.client import GoogleService
from app.tests.conftest import PASSWORD

ME = "/api/v1/users/me"
NEW = "another-good-password"


def sign_in(client, password, email="asha@example.com"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers={"Authorization": ""})


def change(client, current=PASSWORD, new=NEW):
    return client.post(f"{ME}/password", json={"current_password": current, "new_password": new})


def test_a_new_password(client):
    assert change(client).status_code == 204
    assert client.get(ME).status_code == 200  # this device stays signed in
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert sign_in(client, PASSWORD).status_code == 401
    assert sign_in(client, NEW).status_code == 200


def test_other_devices_are_signed_out(client, make_client):
    stranger = make_client("else@example.com")
    phone = {"Authorization": f"Bearer {sign_in(client, PASSWORD).json()['access_token']}"}
    assert client.get(ME, headers=phone).status_code == 200
    assert change(client).status_code == 204
    assert client.get(ME, headers=phone).status_code == 401
    assert client.get(ME).status_code == 200 and stranger.get(ME).status_code == 200


def test_the_current_password_is_needed(client):
    refused = change(client, current="a-wrong-password")
    assert (refused.status_code, refused.json()["error"]["code"]) == (400, "wrong_password")
    assert change(client, new="short").status_code == 422
    refused = client.post(f"{ME}/delete", json={"password": "a-wrong-password"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (400, "wrong_password")
    assert sign_in(client, PASSWORD).status_code == 200


def test_guessing_is_stopped(client, still_clock):
    codes = [client.post(f"{ME}/delete", json={"password": "guess"}).status_code for _ in range(5)]
    codes += [change(client, current="guess").status_code for _ in range(5)]
    assert codes[0] == 400 and codes[-1] == 429


@pytest.fixture
def full(client, db, add_task, monkeypatch):
    """An account with rows in as many tables as possible."""
    asked = []
    monkeypatch.setattr(GoogleService, "_post", lambda self, url, **kw: asked.append(url))
    project = client.post("/api/v1/projects", json={"name": "Bakery"}).json()
    first = add_task("Milk", project_id=project["id"], steps=["Go"])
    add_task("Tea", depends_on=[first["id"]])
    plan = client.post("/api/v1/planner/proposals", json={"available_minutes": 200}).json()
    client.post(f"/api/v1/planner/plans/{plan['id']}/approve")
    session = client.post("/api/v1/focus/sessions", json={"task_id": first["id"]}).json()
    client.post(f"/api/v1/focus/sessions/{session['id']}/interruptions", json={"reason": "Phone"})
    mine = uuid.UUID(client.user_id)
    talk = Conversation(user_id=mine, title="Tea")
    db.add_all([
        talk, Commitment(user_id=mine, person="Mercy", what="Bring sugar"),
        GoogleAccount(user_id=mine, email="a@b.c", scopes="s", refresh_token="odd"),
        Recording(user_id=mine, client_id=uuid.uuid4(), title="Budget", started_at=func.now(), seconds=60,
                  status="ready", job_id="j"),
    ])
    db.flush()
    db.add(Message(user_id=mine, conversation_id=talk.id, role="user", content="Tea please"))
    db.commit()


def rows(db):
    db.expire_all()
    tables = Base.metadata.sorted_tables
    return {t.name: n for t in tables if (n := db.scalar(select(func.count()).select_from(t)))}


def test_nothing_of_a_deleted_account_is_left(client, make_client, db, full):
    before = rows(db)
    assert len(before) >= 15
    other = make_client("else@example.com")
    alone = {"users": 1, "user_preferences": 1, "auth_sessions": 1}
    deleted = client.post(f"{ME}/delete", json={"password": PASSWORD})
    assert deleted.status_code == 204, deleted.text
    assert rows(db) == alone
    assert db.scalar(select(User.email)) == "else@example.com" and other.get(ME).status_code == 200
    assert client.get(ME).status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert sign_in(client, PASSWORD).status_code == 401
    assert make_client("asha@example.com").get("/api/v1/tasks").json()["total"] == 0  # the address is free again
