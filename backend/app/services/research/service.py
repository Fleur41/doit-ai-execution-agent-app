"""Looks a topic up and writes a short report that says where each fact comes from.

Without a search key it uses Wikipedia, which is open to everyone. With SEARCH_API_KEY (Brave Search) it searches the
whole web. Only the search words leave the server for these sites, never who is asking."""

import json
import logging
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import quote

import httpx
from pydantic import TypeAdapter, ValidationError

from app.agents.prompts import RESEARCH_PROMPT
from app.core.clock import utcnow, zone
from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailable
from app.models import User
from app.schemas.common import Link
from app.services.links.reader import Unreadable, clean, read_page
from app.services.sarvam.client import AIUnavailable, SarvamService

log = logging.getLogger("doit.research")

BRAVE = "https://api.search.brave.com/res/v1/web/search"
MAX_SOURCES = 5
MAX_EACH = 7000  # characters of each source


@dataclass
class Source:
    title: str
    url: str
    text: str


@lru_cache
def get_http() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(10, connect=5), headers={"User-Agent": "DOIT/1.0"})


def research(sarvam: SarvamService, user: User, topic: str, searches: Sequence[str]) -> dict:
    sources = _find(user, [s for s in searches if s.strip()][:3] or [topic[:200]])
    if not sources:
        raise AppError("Nothing was found about that. Try once more with other, simpler search words.")
    about = {
        "today": f"{utcnow().astimezone(zone(user)):%d %B %Y}", "question": topic,
        "sources": [{"number": n, "title": s.title, "text": s.text[:MAX_EACH]} for n, s in enumerate(sources, 1)],
    }
    messages = [
        {"role": "system", "content": RESEARCH_PROMPT},
        {"role": "user", "content": json.dumps(about, ensure_ascii=False)},
    ]
    try:
        text = sarvam.chat(messages, max_tokens=6000).text
    except AIUnavailable:  # now and then the model thinks until its tokens run out
        text = sarvam.chat(messages, max_tokens=6000, reason=False).text
    text, used = _cited(text[:12_000], len(sources))
    shown = [{"number": n, "title": s.title, "url": s.url} for n, s in enumerate(sources, 1) if n in used or not used]
    return {"text": text, "sources": shown}


def _cited(text: str, count: int) -> tuple[str, set[int]]:
    """Every [2] must point at a real source. "[1, 2]" becomes "[1][2]"."""
    used: set[int] = set()

    def check(match: re.Match[str]) -> str:
        numbers = [n for n in map(int, re.findall(r"\d+", match[0])) if 1 <= n <= count]
        used.update(numbers)
        return "".join(f"[{n}]" for n in numbers)

    return re.sub(r"\[\d{1,2}(?:\s*[,;]\s*\d{1,2})*\]", check, text), used


def _find(user: User, searches: Sequence[str]) -> list[Source]:
    key = get_settings().search_api_key
    try:
        with ThreadPoolExecutor(max_workers=MAX_SOURCES) as pool:
            language = user.preferences.language.split("-")[0]
            look = (lambda q: _brave(q, key)) if key else (lambda q: _wikipedia(q, language))
            lists = list(pool.map(look, searches))
            found: dict[str, Source] = {}
            for rank in range(max(map(len, lists), default=0)):  # the best of every search first
                for results in lists:
                    if rank < len(results):
                        found.setdefault(results[rank].url, results[rank])
            chosen = list(found.values())[:MAX_SOURCES]
            return [s for s in pool.map(_open if key else _article, chosen) if s.text.strip()]
    except httpx.HTTPError as exc:
        log.warning("search failed: %s", type(exc).__name__)
        raise ServiceUnavailable("The search is not available right now. Please try again in a moment.") from exc


def _get(url: str, **request) -> dict:
    res = get_http().get(url, **request)
    res.raise_for_status()
    return res.json()


def _brave(query: str, key: str) -> list[Source]:
    data = _get(BRAVE, params={"q": query[:380], "count": 5}, headers={"X-Subscription-Token": key})
    found = []
    for r in (data.get("web") or {}).get("results") or []:
        try:
            url = TypeAdapter(Link).validate_python(r.get("url", ""))
        except ValidationError:
            continue
        found.append(Source(_words(r.get("title", ""))[:200] or url, clean(url), _words(r.get("description", ""))))
    return found


def _open(source: Source) -> Source:
    try:
        page = read_page(source.url)
    except Unreadable:
        return source  # what the search said about it has to do
    return Source(source.title, source.url, page.text or source.text)


def _wikipedia(query: str, language: str) -> list[Source]:
    site = "en" if query.isascii() or not re.fullmatch(r"[a-z]{2,3}", language) else language
    params = {"action": "query", "list": "search", "srsearch": query[:280], "srlimit": 3, "format": "json"}
    results = (_get(f"https://{site}.wikipedia.org/w/api.php", params=params).get("query") or {}).get("search") or []
    return [
        Source(r["title"], f"https://{site}.wikipedia.org/wiki/{quote(r['title'].replace(' ', '_'))}", "")
        for r in results
    ]


def _article(source: Source) -> Source:
    params = {
        "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": source.title,
        "format": "json", "formatversion": 2,
    }
    pages = (_get(source.url.partition("/wiki/")[0] + "/w/api.php", params=params).get("query") or {}).get("pages")
    return Source(f"{source.title} (Wikipedia)", source.url, (pages or [{}])[0].get("extract") or "")


def _words(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", "", html).split())
