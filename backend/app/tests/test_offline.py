"""Tasks that an app added while it had no connection."""

import uuid

T = "/api/v1/tasks"


def test_a_task_that_is_sent_twice_is_added_once(client, make_client):
    task = {"id": str(uuid.uuid4()), "title": "Buy stamps", "steps": ["Find the shop"]}
    first = client.post(T, json=task).json()
    assert first["id"] == task["id"]
    client.patch(f"{T}/{task['id']}", json={"title": "Buy ten stamps"})
    assert client.post(T, json=task).json()["title"] == "Buy ten stamps"
    assert client.get(T).json()["total"] == 1
    other = make_client("else@example.com")
    assert other.post(T, json=task).status_code == 400 and other.get(T).json()["total"] == 0
