from datetime import timedelta

from app.core.clock import utcnow

T = "/api/v1/tasks"


def test_star_and_filter(client, add_task):
    add_task("Plain")
    star = add_task("Bright", starred=True)
    assert [t["title"] for t in client.get(f"{T}?starred=true").json()["items"]] == ["Bright"]
    assert client.patch(f"{T}/{star['id']}", json={"starred": False}).json()["starred"] is False
    assert client.get(f"{T}?starred=true").json()["total"] == 0


def test_counts(client, make_client, add_task):
    done, begun = add_task(), add_task()
    add_task()
    client.patch(f"{T}/{done['id']}", json={"status": "completed"})
    client.patch(f"{T}/{begun['id']}", json={"status": "in_progress"})
    assert client.get(f"{T}/counts").json() == {"open": 2, "in_progress": 1, "completed": 1}
    project = client.post("/api/v1/projects", json={"name": "Launch"}).json()
    add_task(project_id=project["id"])
    assert client.get(f"{T}/counts?project_id={project['id']}").json()["open"] == 1
    assert make_client("sam@example.com").get(f"{T}/counts").json()["open"] == 0


def test_a_repeating_task_remembers_when_it_was_done(client, add_task):
    task = add_task(repeat="daily", starred=True, deadline=(utcnow() + timedelta(hours=1)).isoformat())
    assert task["done_days"] == []
    for n in range(1, 17):
        client.patch(f"{T}/{task['id']}", json={"status": "completed"})
        [task] = client.get(f"{T}?status=open").json()["items"]
        assert len(task["done_days"]) == min(n, 14) and task["starred"]
    assert task["done_days"][-1] == utcnow().date().isoformat()
