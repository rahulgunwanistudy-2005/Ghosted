"""Polite, bounded HTTP fetching with robots.txt support and same-origin rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from protego import Protego

from ghosted_engine.errors import ExternalCallError

USER_AGENT = "GhostedBot/0.1 (+https://github.com/rahulgunwanistudy-2005/Ghosted; owner-authorised funnel check)"
MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Page:
    url: str
    status: int
    html: str
    content_type: str


def normalise_domain(raw: str) -> str:
    raw = raw.strip().lower()
    if "://" not in raw:
        raw = "https://" + raw
    host = urlsplit(raw).hostname or ""
    host = host.removeprefix("www.")
    if not host or "." not in host or " " in host:
        raise ValueError(f"not a domain: {raw!r}")
    return host


def same_site(url: str, domain: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == domain or host.endswith("." + domain)


def clean_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", parts.query, ""))


@dataclass
class Fetcher:
    timeout_s: float = 15.0
    transport: httpx.AsyncBaseTransport | None = None
    respect_robots: bool = True
    _robots: dict[str, Protego | None] = field(default_factory=dict)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self.timeout_s,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5"},
            transport=self.transport,
        )

    async def allowed(self, client: httpx.AsyncClient, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                resp = await client.get(urljoin(origin, "/robots.txt"))
                self._robots[origin] = Protego.parse(resp.text) if resp.status_code == 200 else None
            except httpx.HTTPError:
                self._robots[origin] = None
        rules = self._robots[origin]
        return True if rules is None else bool(rules.can_fetch(url, "GhostedBot"))

    async def get(self, client: httpx.AsyncClient, url: str) -> Page:
        try:
            if not await self.allowed(client, url):
                raise ExternalCallError(url, "disallowed by robots.txt")
            resp = await client.get(url)
        except httpx.TimeoutException as exc:
            raise ExternalCallError(url, "timed out") from exc
        except httpx.HTTPError as exc:
            raise ExternalCallError(url, type(exc).__name__) from exc
        ctype = resp.headers.get("content-type", "")
        body = resp.content[:MAX_BYTES].decode(resp.encoding or "utf-8", "replace")
        return Page(url=str(resp.url), status=resp.status_code, html=body, content_type=ctype)
