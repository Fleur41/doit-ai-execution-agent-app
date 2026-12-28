import json

import httpx
import pytest

from app.core.config import get_settings
from app.services.links.reader import Unreadable, WebPage
from app.services.research import service
from app.services.research.service import BRAVE, _cited
from app.tests.fakes import text, tool
from app.tests.test_agent import send


class FakeWeb:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.found = ["Heat pump", "Boiler"]
        self.broken = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.broken:
            return httpx.Response(503)
        q = request.url.params
        if str(request.url).startswith(BRAVE):
            good = {"title": "A <b>good</b> page", "url": "https://example.com/a", "description": "Snippet"}
            return httpx.Response(200, json={"web": {"results": [good, {"title": "Bad", "url": "javascript:x"}]}})
        if q.get("list") == "search":
            return httpx.Response(200, json={"query": {"search": [{"title": t} for t in self.found]}})
        return httpx.Response(200, json={"query": {"pages": [{"extract": f"About {q['titles']}."}]}})


@pytest.fixture
def web(monkeypatch):
    fake = FakeWeb()
    client = httpx.Client(transport=httpx.MockTransport(fake), headers={"User-Agent": "DOIT/1.0"})
    monkeypatch.setattr(service, "get_http", lambda: client)
    monkeypatch.setattr(get_settings(), "search_api_key", "")
    return fake


def look_up(client, sarvam, *replies):
    sarvam.replies = [tool("research", {"topic": "How do heat pumps work?", "searches": ["heat pump"]}), *replies]
    return send(client, "Find out how heat pumps work")["executions"][0]


def test_report_with_sources(client, sarvam, web):
    done = look_up(client, sarvam, text("They move heat [1]. More [2, 9]."), text("Here it is."))
    assert done["status"] == "executed" and done["result"]["text"] == "They move heat [1]. More [2]."
    assert [s["number"] for s in done["result"]["sources"]] == [1, 2]
    assert done["result"]["sources"][0]["url"] == "https://en.wikipedia.org/wiki/Heat_pump"
    asked = json.loads(sarvam.requests[1].content)["messages"][1]["content"]
    assert "About Heat pump." in asked


def test_nothing_about_the_user_leaves(client, sarvam, web):
    look_up(client, sarvam, text("Report [1]."), text("Done."))
    me = client.get("/api/v1/users/me").json()
    for r in web.requests:
        sent = f"{r.url} {dict(r.headers)}"
        assert me["email"] not in sent and me["id"] not in sent


def test_nothing_found_and_no_connection(client, sarvam, web):
    web.found = []
    assert "Nothing was found" in look_up(client, sarvam, text("Sorry."))["error"]
    web.broken = True
    assert "not available" in look_up(client, sarvam, text("Sorry."))["error"]


@pytest.mark.parametrize(("page", "expected"), [(WebPage(text="The whole page"), "The whole page"), (None, "Snippet")])
def test_the_whole_web_with_a_key(client, sarvam, web, monkeypatch, page, expected):
    def read(url):
        if page is None:
            raise Unreadable("closed")
        return page

    monkeypatch.setattr(get_settings(), "search_api_key", "secret-key")
    monkeypatch.setattr(service, "read_page", read)
    done = look_up(client, sarvam, text("Report [1]."), text("Done."))
    assert done["result"]["sources"] == [{"number": 1, "title": "A good page", "url": "https://example.com/a"}]
    assert web.requests[0].headers["x-subscription-token"] == "secret-key"
    assert expected in json.loads(sarvam.requests[1].content)["messages"][1]["content"]


def test_only_real_sources_are_cited():
    assert _cited("A [1][7]. B [2; 3]. C [2024].", 3) == ("A [1]. B [2][3]. C [2024].", {1, 2, 3})
