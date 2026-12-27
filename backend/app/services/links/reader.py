"""Opens a web page that the user saved, and takes out its text.

The address can come from anywhere, so the server only talks to public web servers: never to itself, its database or
the network it runs in. The name is looked up once, and the connection goes to exactly the address that was checked."""

import ipaddress
import json
import logging
import re
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

log = logging.getLogger("doit.links")

MAX_BYTES = 2 * 1024 * 1024
MAX_TEXT = 12_000
PATIENCE = 12  # seconds for everything together
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DOIT/1.0)", "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8",
    "Accept-Language": "en;q=0.8,*;q=0.5",
}
TRACKING = re.compile(r"utm_\w+|fbclid|gclid|dclid|msclkid|igshid|igsh|mc_eid|mc_cid|ref_src")
SILENT = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "form", "button", "iframe"}
MAIN = {"main", "article"}
BLOCKS = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "section", "article", "blockquote", "dd", "dt"}


class Unreadable(Exception):
    """The reason is for the log only: it could tell a stranger what is inside the server's network."""


@dataclass
class WebPage:
    title: str = ""
    summary: str = ""
    text: str = ""  # the beginning of it
    words: int = 0  # in all of it
    facts: str = ""  # what the page says about itself for search engines, such as the start of an event


def clean(url: str) -> str:
    """Without the parts that only tell a website where its visitors come from."""
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if not TRACKING.fullmatch(k)]
    query = parts.query if len(kept) == len(pairs) else urlencode(kept)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def site(url: str) -> str:
    return (urlsplit(url).hostname or url).removeprefix("www.")


def read_page(url: str) -> WebPage:
    """Raises Unreadable."""
    try:
        data, kind, charset = _fetch(url)
        text = _decode(data, charset)
        if kind == "text/plain":
            return WebPage(text=text[:MAX_TEXT], words=len(text.split()))
        reader = _Reader()
        reader.feed(text)
        return reader.page()
    except Unreadable as exc:
        log.info("page not read: %s", exc)
        raise
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as exc:  # ValueError: a malformed address
        log.info("page not read: %s", type(exc).__name__)
        raise Unreadable(type(exc).__name__) from exc


def _fetch(url: str) -> tuple[bytes, str, str | None]:
    end = monotonic() + PATIENCE
    for _ in range(6):  # redirects are followed by hand, because each one could lead inside
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.port not in (None, 80, 443):
            raise Unreadable("not an ordinary web address")
        host = parts.hostname.encode("idna").decode()
        target = httpx.URL(url).copy_with(host=_public_address(host), username=None, password=None, fragment=None)
        headers = HEADERS | {"Host": host if parts.port is None else f"{host}:{parts.port}"}
        with (
            _client() as client,
            client.stream("GET", target, headers=headers, extensions={"sni_hostname": host}) as response,
        ):
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                continue
            kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if response.status_code != 200 or kind not in ("text/html", "application/xhtml+xml", "text/plain"):
                raise Unreadable(f"status {response.status_code}, {kind or 'no type'}")
            data = b""
            for chunk in response.iter_bytes(65_536):
                data += chunk
                if len(data) >= MAX_BYTES or monotonic() > end:
                    break
            return data[:MAX_BYTES], kind, response.charset_encoding
    raise Unreadable("too many redirects")


def _client() -> httpx.Client:
    # trust_env: a proxy would look the name up again, and could reach what must stay out of reach.
    return httpx.Client(timeout=5, trust_env=False)


def _public_address(host: str) -> str:
    """Every address of the name has to be public. IPv4 only: IPv6 has many ways to write a private IPv4 address."""
    found = {str(entry[4][0]) for entry in socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)}
    for address in found:
        ip = ipaddress.IPv4Address(address)
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise Unreadable("not a public address")
    return min(found)


def _decode(data: bytes, charset: str | None) -> str:
    named = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:4096], re.I)
    for name in (charset, named and named[1].decode(), "utf-8"):
        try:
            if name:
                return data.decode(name, "replace")
        except LookupError:
            continue
    return data.decode("utf-8", "replace")


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.titles: dict[str, str] = {"title": "", "h1": ""}
        self.words: list[str] = []
        self.main: list[str] = []  # only what is inside <main> or <article>
        self.depth = 0
        self.facts: list[str] = []
        self.silent: list[str] = []  # the elements we are in whose text is not for readers
        self.inside = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        about = {k: v or "" for k, v in attrs}
        if tag == "meta":
            name = (about.get("property") or about.get("name") or about.get("itemprop") or "").lower()
            self.meta.setdefault(name, about.get("content", "").strip())
        elif tag == "script" and about.get("type", "").lower() == "application/ld+json":
            self.silent.append(tag)
            self.inside = "facts"
        elif tag in SILENT:
            self.silent.append(tag)
        elif tag in self.titles and not self.titles[tag]:
            self.inside = tag
        self.depth += tag in MAIN
        self._write("\n" if tag in BLOCKS else "")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.silent:  # also closes what was left open inside it
            del self.silent[len(self.silent) - 1 - self.silent[::-1].index(tag) :]
        if tag == self.inside or (tag == "script" and self.inside == "facts"):
            self.inside = ""
        self._write("\n" if tag in BLOCKS else "")
        self.depth = max(0, self.depth - (tag in MAIN))

    def handle_data(self, data: str) -> None:
        if self.inside == "facts":
            self.facts.append(data)
        elif self.inside in self.titles and not self.silent:
            self.titles[self.inside] += data
        if not self.silent and self.inside != "title":
            self._write(data)

    def _write(self, text: str) -> None:
        self.words.append(text)
        if self.depth:
            self.main.append(text)

    def page(self) -> WebPage:
        main = "".join(self.main)  # without the menus around it, unless the page has next to nothing in there
        lines = (" ".join(x.split()) for x in (main if len(main) > 500 else "".join(self.words)).splitlines())
        text = "\n".join(line for line in lines if line)
        title = self.meta.get("og:title") or self.titles["title"] or self.titles["h1"]
        summary = self.meta.get("og:description") or self.meta.get("description") or ""
        facts = [self.meta[k] for k in ("duration", "startdate", "validthrough") if self.meta.get(k)]
        return WebPage(
            title=" ".join(title.split())[:200], summary=" ".join(summary.split())[:500],
            text=text[:MAX_TEXT], words=len(text.split()),
            facts=" ".join(facts + _known(self.facts))[:3000],
        )


def _known(blocks: list[str]) -> list[str]:
    """Only the facts that matter for a task: times, kinds and names."""
    wanted = {"@type", "startDate", "endDate", "validThrough", "datePosted", "duration", "totalTime", "timeRequired"}
    found: list[str] = []

    def walk(value: object) -> None:
        if isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            found.extend(f"{k}: {v}" for k, v in value.items() if k in wanted and isinstance(v, str))
            for item in value.values():
                walk(item)

    for block in blocks[:10]:
        try:
            walk(json.loads(block))
        except (ValueError, RecursionError):
            continue
    return found[:40]
