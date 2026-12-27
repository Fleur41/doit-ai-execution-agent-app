import uuid
from datetime import UTC, datetime, timedelta

from app.models import Conversation, Message, Recording, Task
from app.services.search.service import excerpt

NOW = datetime(2027, 1, 6, 6, tzinfo=UTC)


def find(client, q):
    response = client.get("/api/v1/search", params={"q": q})
    assert response.status_code == 200, response.text
    return response.json()


def titles(client, q):
    data = find(client, q)
    return [t["title"] for t in data["tasks"]]


def meeting(db, client, title="Launch", **fields):
    r = Recording(
        user_id=uuid.UUID(client.user_id), client_id=uuid.uuid4(), title=title, seconds=60, job_id="j",
        **{"started_at": NOW, "status": "ready", **fields},
    )
    db.add(r)
    db.commit()
    return str(r.id)


def talk(db, client, title, *said, days=0):
    """`said` begins with the user and takes turns."""
    mine = uuid.UUID(client.user_id)
    c = Conversation(user_id=mine, title=title, updated_at=NOW + timedelta(days=days))
    db.add(c)
    db.flush()
    db.add_all(
        Message(user_id=mine, conversation_id=c.id, role=("user", "assistant")[i % 2], content=text,
                created_at=NOW + timedelta(minutes=i))
        for i, text in enumerate(said)
    )
    db.commit()
    return str(c.id)


def test_every_part_of_a_task_is_searched(client, db, add_task):
    add_task("Plan the party", description="Ask Mercy about the CAKE")
    add_task("Shopping", steps=["Buy candles"])
    add_task("Read later", link="https://example.com/sourdough")
    add_task("Write a letter")
    db.query(Task).filter_by(title="Write a letter").update({"output": "Dear landlord, the roof leaks."})
    db.commit()
    assert titles(client, "cake") == ["Plan the party"]
    assert titles(client, "candles") == ["Shopping"]
    assert titles(client, "sourdough") == ["Read later"]
    assert titles(client, "roof") == ["Write a letter"]
    assert titles(client, "party mercy") == ["Plan the party"]  # in different places
    assert titles(client, "party candles") == []


def test_open_ones_and_titles_come_first(client, add_task):
    done = add_task("Bread for school")
    client.patch(f"/api/v1/tasks/{done['id']}", json={"status": "completed"})
    add_task("Groceries", description="bread and milk")
    add_task("Bake bread")
    data = find(client, "bread")
    assert [t["title"] for t in data["tasks"]] == ["Bake bread", "Groceries", "Bread for school"]
    assert list(data["excerpts"].values()) == ["bread and milk"]


def test_signs_and_empty_words(client, add_task):
    add_task("Give 100% today")
    add_task("Rename my_file")
    add_task("चाय खरीदना")
    assert titles(client, "100%") == ["Give 100% today"]
    assert titles(client, "%") == ["Give 100% today"]
    assert titles(client, "_") == ["Rename my_file"]
    assert titles(client, "चाय") == ["चाय खरीदना"]
    assert titles(client, "  ") == titles(client, "\0") == []
    assert client.get("/api/v1/search", params={"q": "a" * 101}).status_code == 422


def test_a_repeating_task_is_shown_once_as_finished(client, add_task):
    task = add_task("Water the plants", repeat="daily", deadline=(datetime.now(UTC) + timedelta(hours=1)).isoformat())
    for _ in range(3):
        client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "completed"})
        task = next(t for t in find(client, "plants")["tasks"] if t["status"] != "completed")
    assert [t["status"] == "completed" for t in find(client, "plants")["tasks"]] == [False, True]


def test_projects_and_meetings(client, db):
    client.post("/api/v1/projects", json={"name": "Bakery launch"})
    long_ago = NOW - timedelta(days=400)
    old = meeting(db, client, "Budget", started_at=long_ago, transcript="Mercy: the launch costs 40,000.")
    new = meeting(db, client, "Launch", minutes="## Decisions\n- Live on **Tuesday**")
    data = find(client, "launch")
    assert [p["name"] for p in data["projects"]] == ["Bakery launch"]
    assert [m["id"] for m in data["meetings"]] == [new, old]
    assert data["excerpts"] == {old: "Mercy: the launch costs 40,000."}
    assert find(client, "launch tuesday")["excerpts"] == {new: "Decisions - Live on Tuesday"}


def test_only_your_own(client, db, make_client, add_task):
    add_task("Secret plan")
    client.post("/api/v1/projects", json={"name": "Secret project"})
    meeting(db, client, "Secret meeting")
    talk(db, client, "Secret talk", "A secret word")
    other = find(make_client("else@example.com"), "secret")
    assert other["tasks"] == other["projects"] == other["meetings"] == other["conversations"] == []


def test_more_than_is_shown(client, add_task):
    for n in range(31):
        add_task(f"Box {n}")
    data = find(client, "box")
    assert len(data["tasks"]) == 30 and data["more"]


def test_an_excerpt_keeps_whole_words():
    text = "one " * 40 + "needle " + "two " * 40
    found = excerpt(["needle"], "Title", ["nothing", text])
    assert found.startswith("…one") and found.endswith("two…") and "needle" in found and len(found) < 140
    assert excerpt(["title"], "Title", [text]) == ""


def test_conversations(client, db):
    said = "Plan my trip", "Fly to **Mombasa** on Friday.", "And the hotel?", "Ask Mercy."
    old = talk(db, client, "Plan my trip", *said)
    new = talk(db, client, "Mombasa hotel", "Mombasa hotel", "Which one?", days=1)
    later = talk(db, client, "Hello", "Is the hotel far?", "Not from Mombasa.", days=2)
    talk(db, client, "Bread", "Bread", "Done.")
    data = find(client, "mombasa hotel")
    assert [c["id"] for c in data["conversations"]] == [new, later, old]  # its title has both words
    assert data["excerpts"] == {later: "DOIT: Not from Mombasa.", old: "You: And the hotel?"}
    assert find(client, "trip mercy")["excerpts"] == {old: "DOIT: Ask Mercy."}
    assert find(client, "bread")["excerpts"] == find(client, "bread")["places"] == {}
    said = {str(m.id): m.content for m in db.query(Message)}
    assert {c: said[m] for c, m in data["places"].items()} == {later: "Not from Mombasa.", old: "And the hotel?"}
    assert find(client, "mombasa bread")["conversations"] == []


def test_more_conversations_than_are_shown(client, db):
    for n in range(11):
        talk(db, client, f"Talk {n}", "Bananas", days=n)
    data = find(client, "bananas")
    assert [c["title"] for c in data["conversations"]] == [f"Talk {n}" for n in range(10, 0, -1)] and data["more"]
