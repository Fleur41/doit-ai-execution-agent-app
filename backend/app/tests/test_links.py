"""Saved web pages: which addresses are opened, what is read, and the task that comes out."""

import json
import socket
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.services.links import reader
from app.tests.fakes import text, tool
from app.tests.test_agent import decide, send

URL = "/api/v1/agent/link"
PAGE = """<html><head><title>Sourdough for beginners | Bread Blog</title><meta charset="utf-8">
<meta name="description" content="How to bake your first loaf."><script>var secret = 1</script>
<script type="application/ld+json">{"@type": "Event", "startDate": "2030-05-01", "offers": [{"price": "9"}]}</script>
</head><body><nav>Home Shop</nav><h1>Sourdough</h1><p>Mix flour &amp; water.</p><div>Wait<br>a day.</div>
<footer>Cookies</footer></body></html>"""


@pytest.fixture
def web(monkeypatch):
    """A pretend internet. `sites` maps a name to its address, `pages` a URL to its answer."""
    net = SimpleNamespace(sites={"bread.example": "93.184.216.34"}, pages={}, asked=[])

    def lookup(host, *_):
        if host not in net.sites:
            raise socket.gaierror("unknown")
        found = net.sites[host]
        return [(2, 1, 6, "", (ip, 0)) for ip in ([found] if isinstance(found, str) else found)]

    def answer(request):
        net.asked.append(request)
        url = f"{request.url.scheme}://{request.headers['host']}{request.url.raw_path.decode()}"
        return net.pages.get(url, httpx.Response(404))

    monkeypatch.setattr(reader.socket, "getaddrinfo", lookup)
    monkeypatch.setattr(reader, "_client", lambda: httpx.Client(transport=httpx.MockTransport(answer)))
    return net


def html(body=PAGE, **headers):
    return httpx.Response(200, html=body, headers=headers)


def idea(**fields):
    base = {"title": "Read: Sourdough", "summary": "Bread in a day.", "minutes": 7, "day": None, "time": None}
    return text(json.dumps(base | fields))


def save(client, url="https://bread.example/first", title="", client_id=None):
    return client.post(URL, json={"url": url, "title": title, "client_id": str(client_id or uuid.uuid4())})


def test_a_page_becomes_a_task(client, sarvam, web):
    web.pages["https://bread.example/first?id=3"] = html()
    sarvam.replies = [idea(title="Bake sourdough", day="2030-05-01", time="09:00")]
    reply = save(client, "https://bread.example/first?utm_source=x&id=3&fbclid=abc").json()
    [card] = reply["executions"]
    task = card["preview"]["task"]
    assert (task["title"], task["link"]) == ("Bake sourdough", "https://bread.example/first?id=3")
    assert (task["category"], task["estimated_minutes"]) == ("Links", 5) and task["deadline"].startswith("2030-05-01")
    assert reply["content"].startswith("Bread in a day.")

    [request] = web.asked  # to the address that was checked, under the name of the site
    assert (request.url.host, request.headers["host"]) == ("93.184.216.34", "bread.example")
    assert request.extensions["sni_hostname"] == "bread.example" and "cookie" not in request.headers
    about = json.loads(sarvam.body()["messages"][1]["content"])
    assert about["title"].startswith("Sourdough for") and about["description"] == "How to bake your first loaf."
    assert about["text"] == "Sourdough\nMix flour & water.\nWait\na day." and "startDate: 2030-05-01" in about["facts"]

    assert client.get("/api/v1/tasks").json()["total"] == 0  # nothing before approval
    decide(client, card)
    [saved] = client.get("/api/v1/tasks", params={"category": "Links"}).json()["items"]
    assert saved["link"] == "https://bread.example/first?id=3" and saved["description"] == "Bread in a day."
    web.pages["https://bread.example/first?id=3"] = html()
    sarvam.replies = [idea()]
    assert "already saved it, as “Bake sourdough”" in save(client, "https://bread.example/first?id=3").json()["content"]


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.5", "172.18.0.2", "192.168.1.1", "169.254.169.254", "0.0.0.0", "100.64.0.1", "224.0.0.1",
    ["93.184.216.34", "127.0.0.1"],
])
def test_the_servers_own_network_is_out_of_reach(client, sarvam, web, address):
    web.sites["inside.example"] = address
    web.sites["bread.example"] = "93.184.216.34"
    web.pages["https://bread.example/first"] = httpx.Response(302, headers={"location": "http://inside.example/admin"})
    web.pages["http://inside.example/admin"] = html()
    for url in ("http://inside.example/admin", "https://bread.example/first"):  # directly, and by a redirect
        reply = save(client, url, "Wiki").json()
        assert reply["executions"][0]["preview"]["task"]["title"] == "Read: Wiki"
        assert "could not open" in reply["content"] and reply["engine"] == "basic"
    assert [r.headers["host"] for r in web.asked] == ["bread.example"] and sarvam.requests == []


@pytest.mark.parametrize("answer", [
    httpx.Response(403), httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}),
    httpx.Response(302, headers={"location": "https://bread.example/first"}),
    httpx.Response(302, headers={"location": "file:///etc/passwd"}),
    httpx.Response(302, headers={"location": "http://bread.example:6379/"}),
])
def test_a_page_that_cannot_be_read_is_still_saved(client, sarvam, web, answer):
    web.pages["https://bread.example/first"] = answer
    task = save(client).json()["executions"][0]["preview"]["task"]
    assert (task["title"], task["estimated_minutes"]) == ("Read: bread.example", 10)
    assert len(web.asked) <= 6 and sarvam.requests == []


def test_without_the_ai_the_page_speaks_for_itself(client, sarvam, web):
    web.pages["https://bread.example/first"] = html("<title>Long read</title>" + "<p>word</p>" * 2500)
    sarvam.replies = [httpx.Response(500)]
    reply = save(client).json()
    task = reply["executions"][0]["preview"]["task"]
    assert task["title"] == "Read: Long read" and 10 <= task["estimated_minutes"] <= 15 and reply["engine"] == "basic"


def test_a_day_without_a_time_is_not_due_as_it_begins(client, sarvam, web):
    web.pages["https://bread.example/first"] = html()
    due = []
    for time in (None, "00:00"):
        sarvam.replies = [idea(day="2030-05-01", time=time)]
        due.append(save(client).json()["executions"][0]["preview"]["task"]["deadline"])
    assert due[0] == due[1] and due[0].startswith("2030-05-01")


def test_a_long_article_is_measured_in_full_and_without_the_menu():
    r = reader._Reader()
    text = "<p>several words here</p>" * 2000
    r.feed("<ul>" + "<li>Menu</li>" * 900 + f"</ul><main><article>{text}</article></main>")
    page = r.page()
    assert page.words == 6000 and len(page.text) == reader.MAX_TEXT and "Menu" not in page.text


def test_a_message_with_only_an_address_saves_the_page(client, sarvam, web):
    web.pages["https://www.bread.example/a"] = html()
    web.sites["www.bread.example"] = "93.184.216.34"
    sarvam.replies = [idea()]
    body = {"content": " www.bread.example/a ", "client_id": str(uuid.uuid4())}
    first = client.post("/api/v1/agent/messages", json=body).json()
    again = client.post("/api/v1/agent/messages", json=body).json()
    assert first["id"] == again["id"] and len(web.asked) == 1
    messages = client.get(f"/api/v1/agent/conversations/{first['conversation_id']}/messages").json()
    assert [m["content"] for m in messages][0] == "https://www.bread.example/a"


def test_an_address_inside_a_request_is_not_opened(client, sarvam, web):
    sarvam.replies = [tool("create_task", {"title": "Book it", "link": "https://bread.example/x"}), text("Ready.")]
    [card] = send(client, "Remind me to book https://bread.example/x")["executions"]
    assert card["preview"]["task"]["link"] == "https://bread.example/x" and web.asked == []


@pytest.mark.parametrize("bad", [
    "javascript:alert(1)", "file:///etc/passwd", "https://", "ftp://x.example", "https://bank.example@evil.example/",
    "https://a b.example", "https://x.example:99999/", "hello",
])
def test_only_web_addresses_can_be_saved(client, bad):
    assert save(client, bad).status_code == 422
    assert client.post("/api/v1/tasks", json={"title": "x", "link": bad}).status_code == 422


def test_a_link_can_be_changed_and_removed(client):
    task = client.post("/api/v1/tasks", json={"title": "x", "link": "https://a.example"}).json()
    url = f"/api/v1/tasks/{task['id']}"
    assert client.patch(url, json={"title": "y"}).json()["link"] == "https://a.example"
    assert client.patch(url, json={"link": ""}).json()["link"] is None


def test_broken_pages_do_no_harm():
    for body in ("<nav><p>x", "</nav></p>hello", "<title>", '<script type="application/ld+json">{oops</script>ok', ""):
        r = reader._Reader()
        r.feed(body)
        r.page()
    assert reader._decode("é".encode("latin-1"), "latin-1") == "é"
    assert reader._decode("é".encode(), "no-such-charset") == "é"
