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


def test_a_tick_finds_its_step_after_the_steps_were_edited(client, add_task):
    task = add_task("Trip", steps=["Pack", "Book", "Pack"])
    url, (pack, book, again) = f"{T}/{task['id']}", task["steps"]
    client.patch(f"{url}/steps/{pack['id']}", json={"is_done": True})
    edited = client.patch(url, json={"steps": ["Pay", "Book", "Pack"]}).json()["steps"]
    assert [(s["title"], s["is_done"]) for s in edited] == [("Pay", False), ("Book", False), ("Pack", True)]
    assert [s["id"] for s in edited[1:]] == [book["id"], pack["id"]]
    ticked = client.patch(f"{url}/steps/{book['id']}", json={"is_done": True})
    assert [s["is_done"] for s in ticked.json()["steps"]] == [False, True, True]
    assert client.patch(f"{url}/steps/{again['id']}", json={"is_done": True}).status_code == 404


def test_an_edit_changes_only_what_it_names(client, add_task):
    task = add_task("Trip", steps=["Pack"], category="Home", priority="high")
    after = client.patch(f"{T}/{task['id']}", json={"title": "Long trip"}).json()
    kept = ("category", "priority", "deadline", "steps", "estimated_minutes")
    assert after["title"] == "Long trip" and [after[k] for k in kept] == [task[k] for k in kept]
