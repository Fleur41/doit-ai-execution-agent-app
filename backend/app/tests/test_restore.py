import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import Commitment, Conversation, DailyPlan, Message, Project, Recording, Task

B = "/api/v1/backup"
NOW = datetime.now(UTC)


def save(client) -> bytes:
    response = client.post(B)
    assert response.status_code == 200, response.text
    return response.content


def inside(content: bytes) -> dict:
    return json.loads(zipfile.ZipFile(io.BytesIO(content)).read("doit-backup.json"))


def send(client, content, how="restore"):
    if isinstance(content, dict):
        content = json.dumps(content).encode()
    return client.post(f"{B}/{how}", files={"backup": ("b.zip", content)})


def restore(client, content, how="restore"):
    response = send(client, content, how)
    assert response.status_code == 200, response.text
    return response.json()


def same(data: dict) -> dict:
    """Without what is new for each account or time."""
    def strip(value):
        if isinstance(value, dict):
            return {
                k: strip(v) for k, v in value.items()
                if not k.endswith("_id") and k not in ("id", "updated_at", "created_at", "depends_on", "user")
            }
        return [strip(v) for v in value] if isinstance(value, list) else value
    return strip(data)


@pytest.fixture
def full(client, db, add_task):
    """An account with something of everything."""
    project = client.post("/api/v1/projects", json={"name": "Bakery"}).json()
    first = add_task("Milk", project_id=project["id"], steps=["Go", "Pay"], link="https://example.com/a")
    second = add_task("Tea", depends_on=[first["id"]])
    water = add_task("Water", repeat="daily", deadline=(NOW + timedelta(hours=2)).isoformat())
    plan = client.post("/api/v1/planner/proposals", json={"available_minutes": 200}).json()
    client.post(f"/api/v1/planner/plans/{plan['id']}/approve")
    client.patch(f"/api/v1/tasks/{water['id']}", json={"status": "completed"})
    session = client.post("/api/v1/focus/sessions", json={"task_id": second["id"]}).json()
    client.post(f"/api/v1/focus/sessions/{session['id']}/finish", json={})
    mine = uuid.UUID(client.user_id)
    talk = Conversation(user_id=mine, title="Tea")
    db.add_all([
        talk, Commitment(user_id=mine, person="Mercy", what="Bring sugar"),
        Recording(user_id=mine, client_id=uuid.uuid4(), title="Budget", started_at=NOW, seconds=60, status="ready",
                  job_id="j", minutes="Fine", transcript="Mercy: yes"),
    ])
    db.flush()
    db.add(Message(user_id=mine, conversation_id=talk.id, role="user", content="Tea please"))
    db.commit()
    return save(client)


def test_nothing_twice(client, full):
    result = restore(client, full)
    assert result["adds"] == [] and result["kept"] >= 8
    assert same(inside(save(client))) == same(inside(full))


def test_a_new_account_gets_everything(client, make_client, full):
    """The ids belong to somebody else on this server."""
    other = make_client("new@example.com")
    preview = restore(other, full, "check")
    assert inside(save(other))["tasks"] == []  # nothing before the yes
    result = restore(other, full)
    assert result == preview and result["kept"] == 0
    assert {"4 tasks", "1 project", "1 meeting", "1 promise", "1 conversation", "1 day with a plan"} <= set(
        result["adds"]
    )
    before, after = inside(full), inside(save(other))
    assert same(after) == same(before)
    ids = {t["title"]: t["id"] for t in after["tasks"]}
    tea = next(t for t in after["tasks"] if t["title"] == "Tea")
    assert tea["depends_on"] == [ids["Milk"]]
    assert not {t["id"] for t in after["tasks"]} & {t["id"] for t in before["tasks"]}
    assert sum(t["previous_id"] is not None for t in after["tasks"]) == 1
    assert restore(other, full)["adds"] == []  # still nothing twice
    assert same(inside(save(client))) == same(before)  # and the first account noticed nothing


def test_what_was_deleted_comes_back_and_the_rest_stays(client, full):
    tasks = {t["title"]: t for t in client.get("/api/v1/tasks").json()["items"]}
    client.delete(f"/api/v1/tasks/{tasks['Milk']['id']}")
    client.patch(f"/api/v1/tasks/{tasks['Tea']['id']}", json={"title": "Green tea"})
    result = restore(client, full)
    assert result["adds"] == ["1 task"]
    now = {t["title"]: t for t in client.get("/api/v1/tasks").json()["items"]}
    assert "Green tea" in now and "Tea" not in now
    assert now["Milk"]["id"] == tasks["Milk"]["id"] and now["Milk"]["project_id"]
    assert [s["title"] for s in now["Milk"]["steps"]] == ["Go", "Pay"]


def test_a_project_with_the_same_name_is_used(make_client, db, full):
    other = make_client("new@example.com")
    own = other.post("/api/v1/projects", json={"name": "BAKERY"}).json()
    assert not any("project" in a for a in restore(other, full)["adds"])
    milk = next(t for t in other.get("/api/v1/tasks").json()["items"] if t["title"] == "Milk")
    assert milk["project_id"] == own["id"]
    assert db.scalar(select(func.count()).select_from(Project)) == 2


def test_a_day_that_has_a_plan_keeps_it(make_client, db, full):
    other = make_client("new@example.com")
    other.post("/api/v1/tasks", json={"title": "Mine"})
    plan = other.post("/api/v1/planner/proposals", json={"available_minutes": 200}).json()
    other.post(f"/api/v1/planner/plans/{plan['id']}/approve")
    assert not any("plan" in a for a in restore(other, full)["adds"])
    mine = select(DailyPlan).where(DailyPlan.user_id == uuid.UUID(other.user_id), DailyPlan.status == "active")
    assert [str(p.id) for p in db.scalars(mine)] == [plan["id"]]


def test_the_json_file_alone_works_too(make_client, full):
    assert "4 tasks" in restore(make_client("new@example.com"), inside(full))["adds"]


def test_other_files_are_refused(client, db, full):
    empty, odd = io.BytesIO(), io.BytesIO()
    zipfile.ZipFile(empty, "w").close()
    with zipfile.ZipFile(odd, "w") as z:
        z.writestr("doit-backup.json", "[" * 100_000)
    for content in (b"", b"hello", b"[]", b"PK\x03\x04", empty.getvalue(), odd.getvalue(), full[:-200]):
        response = send(client, content)
        assert response.status_code == 400 and "not a DOIT backup" in response.text, content[:20]
    newer = inside(full) | {"doit_backup": 99}
    assert "newer DOIT" in send(client, newer).text


@pytest.mark.parametrize("change", [
    {"link": "javascript:alert(1)"}, {"title": ""}, {"title": "x" * 201}, {"status": "odd"}, {"estimated_minutes": 0},
    {"deadline": "9999-12-31T23:59:59Z"}, {"repeat": "sometimes"},
])
def test_a_changed_file_is_checked(make_client, db, full, change):
    other = make_client("new@example.com")
    data = inside(full)
    data["tasks"][0] |= change
    assert send(other, data).status_code == 400
    assert db.scalar(select(func.count()).select_from(Task).where(Task.user_id == uuid.UUID(other.user_id))) == 0


def test_a_changed_file_reaches_nobody_else(client, make_client, full, add_task):
    other = make_client("new@example.com")
    data = inside(full)
    theirs = data["tasks"][0]["id"]
    data["tasks"] = [data["tasks"][1] | {
        "id": str(uuid.uuid4()), "depends_on": [theirs], "project_id": str(uuid.uuid4()), "previous_id": theirs,
        "title": "Odd\0",
    }]
    data["plans"] = data["focus_sessions"] = []
    restore(other, data)
    task = other.get("/api/v1/tasks").json()["items"][0]
    assert task["title"] == "Odd" and task["depends_on_ids"] == [] and task["project_id"] is None


def test_too_much_inside(client, monkeypatch, full):
    monkeypatch.setattr("app.services.backup.restore.MAX_UNPACKED", 100)
    assert "too large" in send(client, full).text


def test_only_when_signed_in(client, full):
    client.headers.pop("Authorization")
    assert send(client, full).status_code == 401
