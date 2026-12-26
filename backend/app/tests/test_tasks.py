import pytest


def test_crud_steps_and_filters(client, add_task):
    task = add_task(priority="high", steps=["Open file", "Edit"], deadline="2030-01-01T10:00:00+05:30")
    assert task["deadline"] == "2030-01-01T04:30:00Z"
    url = f"/api/v1/tasks/{task['id']}"
    done = client.patch(f"{url}/steps/{task['steps'][0]['id']}", json={"is_done": True}).json()
    assert [s["is_done"] for s in done["steps"]] == [True, False]
    kept = client.patch(url, json={"title": "New title", "steps": ["Open file", "Send"]}).json()
    assert [(s["title"], s["is_done"]) for s in kept["steps"]] == [("Open file", True), ("Send", False)]
    assert client.patch(url, json={"deadline": None}).json()["deadline"] is None
    assert client.patch(url, json={"status": "completed"}).json()["completed_at"]
    assert client.get("/api/v1/tasks?status=open").json()["total"] == 0
    assert client.get("/api/v1/tasks?status=completed&q=new").json()["total"] == 1
    assert client.get("/api/v1/tasks?q=%25").json()["total"] == 0  # wildcards are escaped
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("bad", [{"title": "  "}, {"title": "x", "estimated_minutes": 1},
                                 {"title": "x", "priority": "asap"}, {"title": "x", "user_id": "me"}])
def test_invalid_tasks_are_rejected(client, bad):
    assert client.post("/api/v1/tasks", json=bad).status_code == 422


def test_search_and_priority_work_together(client, add_task):
    for title, priority in (("Pay rent", "urgent"), ("Pay the plumber", "low"), ("Call Mum", "urgent")):
        add_task(title, priority=priority)

    def found(query):
        return [t["title"] for t in client.get(f"/api/v1/tasks?status=open&{query}").json()["items"]]

    assert sorted(found("priority=urgent")) == ["Call Mum", "Pay rent"]
    assert found("priority=urgent&q=PAY") == ["Pay rent"]
    assert found("priority=high") == []
    assert client.get("/api/v1/tasks?priority=someday").status_code == 422


def test_started_tasks_can_be_listed_alone(client, add_task):
    started = add_task("Write report")
    add_task("Call Mum", category="Family")
    client.patch(f"/api/v1/tasks/{started['id']}", json={"status": "in_progress"})
    assert [t["title"] for t in client.get("/api/v1/tasks?status=in_progress").json()["items"]] == ["Write report"]
    assert client.get("/api/v1/tasks?status=open").json()["total"] == 2  # started tasks are still open
    assert client.get("/api/v1/tasks/categories?status=in_progress").json() == ["general"]


def test_categories_ignore_case(client, make_client, add_task):
    for title, category in (("Report", "Work"), ("Invoice", "work"), ("Run", "Health")):
        add_task(title, category=category)
    done = add_task("Old", category="Travel")
    client.patch(f"/api/v1/tasks/{done['id']}", json={"status": "completed"})

    assert client.get("/api/v1/tasks/categories?status=open").json() == ["work", "health"]
    assert client.get("/api/v1/tasks/categories?status=completed").json() == ["travel"]
    found = client.get("/api/v1/tasks?status=open&category=WORK").json()["items"]
    assert {t["title"] for t in found} == {"Report", "Invoice"}
    assert client.get("/api/v1/tasks?category=wor").json()["total"] == 0
    assert make_client("other@example.com").get("/api/v1/tasks/categories").json() == []


def test_dependency_cycle_is_rejected(client, add_task):
    a = add_task("A")
    b = add_task("B", depends_on=[a["id"]])
    c = add_task("C", depends_on=[b["id"]])
    res = client.patch(f"/api/v1/tasks/{a['id']}", json={"depends_on": [c["id"]]})
    assert res.json()["error"]["code"] == "dependency_cycle"


def test_other_users_tasks_are_invisible(make_client):
    mine, theirs = make_client(), make_client("other@example.com")
    task = mine.post("/api/v1/tasks", json={"title": "Secret"}).json()
    url = f"/api/v1/tasks/{task['id']}"
    assert theirs.get(url).status_code == 404
    assert theirs.patch(url, json={"title": "x"}).status_code == 404
    assert theirs.delete(url).status_code == 404
    assert theirs.post("/api/v1/tasks", json={"title": "x", "depends_on": [task["id"]]}).status_code == 404
    assert theirs.post("/api/v1/planner/proposals", json={"task_ids": [task["id"]]}).status_code == 404
    assert theirs.post("/api/v1/focus/sessions", json={"task_id": task["id"]}).status_code == 404
    assert theirs.get("/api/v1/tasks").json()["total"] == 0


def test_every_private_endpoint_needs_a_token(client):
    client.headers.pop("Authorization")
    client.cookies.clear()
    public = {"/api/v1/health/ready", "/api/v1/system/status", "/api/v1/auth/register", "/api/v1/auth/login",
              "/api/v1/auth/refresh", "/api/v1/auth/logout"}
    paths = client.get("/openapi.json").json()["paths"]
    checked = 0
    for path, operations in paths.items():
        for method in operations:
            if path in public:
                continue
            url = path.replace("{", "").replace("}", "")
            assert client.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked > 25
