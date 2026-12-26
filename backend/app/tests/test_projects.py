"""Projects: grouping tasks, counting progress, and what the assistant does with them."""

import pytest

from app.tests.fakes import plan, text, tool
from app.tests.test_agent import decide, send
from app.tests.test_recordings import promise, promises, ready, speech  # noqa: F401

URL = "/api/v1/projects"


def make(client, name="Bakery launch", **fields):
    return client.post(URL, json={"name": name} | fields)


def add(client, title, project=None, **fields):
    return client.post("/api/v1/tasks", json={"title": title, "project_id": project} | fields).json()


def test_progress_comes_from_the_tasks(client):
    project = make(client, deadline="2030-01-01T10:00:00Z").json()
    assert (project["tasks_open"], project["tasks_done"], project["minutes_left"]) == (0, 0, 0)
    first = add(client, "Flyers", project["id"], estimated_minutes=20)
    add(client, "Photos", project["id"], estimated_minutes=45)
    dropped = add(client, "Radio advert", project["id"])
    add(client, "Something else")
    client.patch(f"/api/v1/tasks/{first['id']}", json={"status": "completed"})
    client.patch(f"/api/v1/tasks/{dropped['id']}", json={"status": "cancelled"})
    [shown] = client.get(URL).json()
    assert (shown["tasks_open"], shown["tasks_done"], shown["minutes_left"]) == (1, 1, 45)
    listed = client.get("/api/v1/tasks", params={"project_id": project["id"], "status": "open"}).json()
    assert [t["title"] for t in listed["items"]] == ["Photos"]


def test_order_colours_and_names(client):
    done, late, soon = (make(client, n, deadline=d).json() for n, d in (
        ("Done", None), ("Late", "2030-02-01T10:00:00Z"), ("Soon", "2030-01-01T10:00:00Z")))
    assert len({p["color"] for p in (done, late, soon)}) == 3
    task = add(client, "Only one", done["id"])
    client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
    make(client, "No date")
    assert [p["name"] for p in client.get(URL).json()] == ["Soon", "Late", "No date", "Done"]
    assert make(client, " late ").status_code == 409
    assert client.patch(f"{URL}/{soon['id']}", json={"name": "LATE"}).status_code == 409
    assert make(client, "  ").status_code == 422
    changed = client.patch(f"{URL}/{late['id']}", json={"name": "late", "color": "red", "deadline": None}).json()
    assert (changed["name"], changed["color"], changed["deadline"]) == ("late", "red", None)


def test_tasks_move_and_outlive_their_project(client):
    project = make(client).json()
    task = add(client, "Flyers")
    url = f"/api/v1/tasks/{task['id']}"
    assert client.patch(url, json={"project_id": project["id"]}).json()["project_id"] == project["id"]
    assert client.patch(url, json={"title": "Print flyers"}).json()["project_id"] == project["id"]
    assert client.patch(url, json={"project_id": None}).json()["project_id"] is None
    client.patch(url, json={"project_id": project["id"]})
    assert client.delete(f"{URL}/{project['id']}").status_code == 204
    assert client.get(url).json()["project_id"] is None and client.get(URL).json() == []


def test_projects_are_private(client, make_client):
    project = make(client).json()
    other = make_client("sam@example.com")
    assert other.get(URL).json() == [] and make(other).status_code == 201
    assert other.patch(f"{URL}/{project['id']}", json={"name": "x"}).status_code == 404
    assert other.delete(f"{URL}/{project['id']}").status_code == 404
    body = {"title": "Sneak in", "project_id": project["id"]}
    assert other.post("/api/v1/tasks", json=body).status_code == 404
    mine = add(other, "Mine")
    assert other.patch(f"/api/v1/tasks/{mine['id']}", json={"project_id": project["id"]}).status_code == 404
    assert other.get("/api/v1/tasks", params={"project_id": project["id"]}).json()["total"] == 0


@pytest.mark.parametrize("name, count", [("bakery LAUNCH", 1), ("Garden", 2)])
def test_a_plan_goes_into_a_project(client, sarvam, name, count):
    make(client)
    sarvam.replies = [
        tool("plan_goals", {"request": "Get ready", "project": name}), plan({"ref": "t1", "title": "Flyers"}),
        text("Here."),
    ]
    [ex] = send(client)["executions"]
    assert ex["preview"]["project"] == name and len(client.get(URL).json()) == 1  # nothing before approval
    assert decide(client, ex).json()["status"] == "executed"
    projects = client.get(URL).json()
    assert len(projects) == count
    assert next(p for p in projects if p["name"].lower() == name.lower())["tasks_open"] == 1


def test_the_assistant_shows_names_not_ids(client, sarvam):
    project = make(client).json()
    task = add(client, "Flyers", project["id"])
    sarvam.replies = [
        tool("update_task", {"task_id": task["id"], "project_id": None}),
        tool("create_task", {"title": "Photos", "project_id": project["id"]}), text("Ready."),
    ]
    moved, created = send(client)["executions"]
    assert '"project": "Bakery launch"' in sarvam.body(0)["messages"][0]["content"]
    assert (moved["preview"]["before"], moved["preview"]["after"]) == ({"project": "Bakery launch"}, {"project": None})
    assert created["preview"]["project"] == "Bakery launch"
    decide(client, moved)
    decide(client, created)
    listed = client.get("/api/v1/tasks", params={"project_id": project["id"]}).json()
    assert [t["title"] for t in listed["items"]] == ["Photos"]


@pytest.mark.parametrize(
    "title, count, project",
    [("Launch", 2, "Launch"), ("Launch", 1, ""), ("", 2, ""), ("PTT-20261226-WA0003", 2, "")],
)
def test_meeting_tasks_get_a_project(client, sarvam, speech, title, count, project):  # noqa: F811
    rec = ready(client, sarvam, speech, title=title)
    sarvam.replies = promises(promises=[promise(f"Job {n}", sentence=2) for n in range(count)])
    [card] = client.post(f"/api/v1/recordings/{rec['id']}/follow-up").json()["executions"]
    assert card["preview"]["project"] == project
    if project:
        body = {"tasks": card["preview"]["tasks"], "available_minutes": 120}
        url = f"/api/v1/agent/executions/{card['id']}"
        assert client.patch(url, json=body).json()["preview"]["project"] == project  # older apps do not send it
        assert client.patch(url, json=body | {"project": ""}).json()["preview"]["project"] == ""
        decide(client, card)
        assert client.get(URL).json() == []
