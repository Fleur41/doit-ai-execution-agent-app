import httpx

from app.tests.fakes import text, tool
from app.tests.test_agent import send

EMAIL = "Subject: Leaking tap\n\nHello [landlord name], the kitchen tap is leaking."


def test_do_a_task_saves_the_work(client, sarvam, add_task):
    task = add_task("Email the landlord", steps=["Mention the tap"])
    assert task["output"] == ""
    url = f"/api/v1/tasks/{task['id']}"
    sarvam.replies = [text(EMAIL), text("Shorter")]
    assert client.post(f"{url}/do", json={}).json()["output"] == EMAIL
    assert client.get(url).json()["output"] == EMAIL and client.get(url).json()["status"] == "pending"
    assert "Mention the tap" in sarvam.body()["messages"][1]["content"]

    assert client.post(f"{url}/do", json={"instructions": "Make it shorter"}).json()["output"] == "Shorter"
    sent = sarvam.body()["messages"][1]["content"]
    assert "Make it shorter" in sent and "Leaking tap" in sent  # a revision starts from the earlier version


def test_failed_work_keeps_the_earlier_version(client, sarvam, add_task):
    url = f"/api/v1/tasks/{add_task('Email the landlord')['id']}"
    sarvam.replies = [text(EMAIL), httpx.Response(500, json={}), httpx.Response(500, json={})]
    client.post(f"{url}/do", json={})
    assert client.post(f"{url}/do", json={}).status_code == 503
    assert client.get(url).json()["output"] == EMAIL


def test_other_peoples_tasks_are_not_found(client, sarvam):
    res = client.post("/api/v1/tasks/00000000-0000-0000-0000-000000000000/do", json={})
    assert res.status_code == 404 and not sarvam.requests


def test_agent_does_the_work_and_can_revise_it(client, sarvam, add_task):
    task = add_task("Email the landlord")
    call = tool("do_work", {"request": "Email about the tap", "task_id": task["id"]})
    sarvam.replies = [call, text(EMAIL), text("Ready.")]
    reply = send(client, "Write the email to my landlord about the tap")
    [done] = reply["executions"]
    assert done["status"] == "executed" and done["result"] == {"text": EMAIL, "task_id": task["id"]}
    assert client.get(f"/api/v1/tasks/{task['id']}").json()["output"] == EMAIL
    seen = sarvam.body()["messages"][-1]["content"]
    assert "[landlord name]" in seen and "kitchen tap" not in seen  # otherwise the reply repeats the text

    sarvam.replies = [tool("do_work", {"request": "Make it shorter"}), text("Shorter"), text("Done.")]
    send(client, "Make it shorter", conversation_id=reply["conversation_id"])
    assert "Leaking tap" in sarvam.body(-2)["messages"][1]["content"]


def test_missing_facts_are_asked_for(client, sarvam, add_task):
    url = f"/api/v1/tasks/{add_task('Write to the bank')['id']}"
    sarvam.replies = [text("QUESTIONS:\n1. What should the letter ask for?\n- Which bank?")]
    got = client.post(f"{url}/do", json={}).json()
    assert got["questions"] == ["What should the letter ask for?", "Which bank?"]
    assert got["output"] == "" and client.get(url).json()["output"] == ""

    sarvam.replies = [text("Dear bank")]
    got = client.post(f"{url}/do", json={"instructions": "Which bank? KCB", "may_ask": False}).json()
    assert got["output"] == "Dear bank" and got["questions"] == []
    assert '"may_ask": false' in sarvam.body()["messages"][1]["content"]


def test_a_form_full_of_blanks_is_not_accepted(client, sarvam, add_task):
    form = "\n".join(f"- [Project {n}] due [date {n}]" for n in range(3))
    url = f"/api/v1/tasks/{add_task('Review my commitments')['id']}"
    sarvam.replies = [text(form), text("Start with the sales report.")]
    assert client.post(f"{url}/do", json={}).json()["output"] == "Start with the sales report."
    assert len(sarvam.requests) == 2


def test_the_writer_sees_the_real_tasks(client, sarvam, add_task):
    add_task("Write the sales report", priority="high")
    sarvam.replies = [text("Done")]
    client.post(f"/api/v1/tasks/{add_task('Review my commitments')['id']}/do", json={})
    assert "Write the sales report" in sarvam.body()["messages"][1]["content"]


def test_agent_passes_the_questions_on(client, sarvam):
    ask = text("QUESTIONS:\nWhich company is it for?")
    sarvam.replies = [tool("do_work", {"request": "Write a cover letter"}), ask, text("Which company is it for?")]
    [done] = send(client, "Write a cover letter")["executions"]
    assert done["result"] == {"questions": ["Which company is it for?"]}
    assert "needs_details" in sarvam.body()["messages"][-1]["content"]


def test_an_answer_that_is_cut_short_is_tried_again(client, sarvam, add_task):
    sarvam.replies = [text("", finish="length"), text(EMAIL)]
    task = add_task("Email the landlord")
    assert client.post(f"/api/v1/tasks/{task['id']}/do", json={}).json()["output"] == EMAIL
    assert sarvam.body(0)["reasoning_effort"] == "low" and not sarvam.body(1).get("reasoning_effort")
