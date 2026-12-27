import csv
import io
import json
import uuid
import zipfile
from datetime import UTC, datetime

import app.models as models
from app.db.base import Base
from app.models import Commitment, Conversation, GoogleAccount, Message, Recording

AT = datetime(2027, 1, 6, 21, 30, tzinfo=UTC)


def backup(client):
    response = client.post("/api/v1/backup")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    return zipfile.ZipFile(io.BytesIO(response.content))


def everything(archive):
    return json.loads(archive.read("doit-backup.json"))


def sheet(archive):
    return list(csv.DictReader(io.StringIO(archive.read("tasks.csv").decode("utf-8-sig"))))


def meeting(db, client, title):
    db.add(Recording(
        user_id=uuid.UUID(client.user_id), client_id=uuid.uuid4(), title=title, started_at=AT, seconds=60,
        status="ready", job_id="job-7", minutes="Live on Tuesday", transcript="Mercy: नमस्ते",
    ))
    db.commit()


def test_a_new_account(client):
    archive = backup(client)
    assert archive.testzip() is None
    assert set(archive.namelist()) == {"Read me.txt", "tasks.csv", "doit-backup.json"}
    assert everything(archive)["tasks"] == [] and sheet(archive) == []


def test_everything_is_in_it(client, db, add_task):
    client.patch("/api/v1/users/me/preferences", json={"timezone": "Africa/Nairobi"})
    project = client.post("/api/v1/projects", json={"name": "Bakery"}).json()
    first = add_task("चाय खरीदना", project_id=project["id"], steps=["Milk"], deadline=AT.isoformat())
    second = add_task("Drink it", depends_on=[first["id"]], description="Slowly")
    plan = client.post("/api/v1/planner/proposals", json={"available_minutes": 120}).json()
    client.post(f"/api/v1/planner/plans/{plan['id']}/approve")
    client.post("/api/v1/focus/sessions", json={"task_id": first["id"]})
    mine = uuid.UUID(client.user_id)
    talk = Conversation(user_id=mine, title="Tea")
    db.add_all([talk, Commitment(user_id=mine, person="Mercy", what="Bring sugar")])
    db.flush()
    db.add(Message(user_id=mine, conversation_id=talk.id, role="user", content="Tea please"))
    meeting(db, client, "Budget: Q1/Q2")
    meeting(db, client, "budget Q1 Q2")

    archive = backup(client)
    data = everything(archive)
    assert data["user"]["preferences"]["timezone"] == "Africa/Nairobi"
    assert [t["title"] for t in data["tasks"]] == ["चाय खरीदना", "Drink it"]
    assert data["tasks"][0]["steps"][0]["title"] == "Milk" and data["tasks"][0]["project_id"] == project["id"]
    assert data["tasks"][1]["id"] == second["id"] and data["tasks"][1]["depends_on"] == [first["id"]]
    assert data["projects"][0]["name"] == "Bakery"
    assert any(b["task_id"] == first["id"] for b in data["plans"][0]["blocks"])
    assert data["focus_sessions"][0]["task_id"] == first["id"]
    assert data["promises"][0]["what"] == "Bring sugar"
    assert data["conversations"][0]["messages"][0]["content"] == "Tea please"
    assert len(data["meetings"]) == 2

    row = sheet(archive)[0]
    assert (row["Title"], row["Project"], row["Steps"]) == ("चाय खरीदना", "Bakery", "[ ] Milk")
    assert row["Due"] == "2027-01-07 00:30"  # as the user's clock shows it
    names = [n for n in archive.namelist() if n.startswith("meetings/")]
    assert names == ["meetings/2027-01-07 Budget Q1 Q2.txt", "meetings/2027-01-07 budget Q1 Q2 (2).txt"]
    assert "Mercy: नमस्ते" in archive.read(names[0]).decode()


def test_no_secrets(client, db):
    db.add(GoogleAccount(user_id=uuid.UUID(client.user_id), email="a@b.c", scopes="s", refresh_token="very-secret"))
    db.commit()
    meeting(db, client, "Talk")
    archive = backup(client)
    text = "".join(archive.read(n).decode() for n in archive.namelist())
    for word in ("password_hash", "$argon2", "$2b$", "very-secret", "refresh_token", "job-7"):
        assert word not in text


def test_new_tables_are_not_forgotten():
    """A new table has to be added to the backup, or here with a reason."""
    left_out = {
        "auth_sessions", "google_accounts",  # secrets
        "agent_executions", "reminders",  # what DOIT did and announced, not what the user has
    }
    saved = {
        "users", "user_preferences", "projects", "tasks", "task_steps", "task_dependencies", "daily_plans",
        "scheduled_tasks", "focus_sessions", "focus_interruptions", "productivity_metrics", "recordings",
        "commitments", "conversations", "messages",
    }
    assert models and set(Base.metadata.tables) == left_out | saved


def test_a_spreadsheet_runs_nothing(client, add_task):
    add_task("=HYPERLINK(1)", description="-1 from the list")
    row = sheet(backup(client))[0]
    assert (row["Title"], row["Notes"]) == ("'=HYPERLINK(1)", "'-1 from the list")


def test_only_your_own(client, make_client, add_task):
    add_task("Secret plan")
    assert everything(backup(make_client("else@example.com")))["tasks"] == []
    client.headers.pop("Authorization")
    assert client.post("/api/v1/backup").status_code == 401
