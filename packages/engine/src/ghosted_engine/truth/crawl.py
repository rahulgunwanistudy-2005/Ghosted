"""Crawl up to 15 same-origin pages, prioritising pricing, security, docs/FAQ and terms."""

from __future__ import annotations

import re
from dataclasses import dataclass

import structlog
from selectolax.lexbor import LexborHTMLParser

from ghosted_engine.errors import ExternalCallError
from ghosted_engine.web.detect import analyse_page
from ghosted_engine.web.fetch import Fetcher, clean_url, same_site

log = structlog.get_logger(__name__)

MAX_PAGES = 15
PRIORITY = (
    (re.compile(r"pric|plan", re.I), 0),
    (re.compile(r"secur|trust|compliance|privacy|gdpr|soc", re.I), 1),
    (re.compile(r"faq|docs|help|support|integrat", re.I), 2),
    (re.compile(r"terms|refund|legal|sla", re.I), 3),
)
SKIP = re.compile(
    r"(blog|careers|jobs|press|login|signin|sign-in|signup|register|\.(pdf|png|jpg|svg|zip))", re.I
)


@dataclass(frozen=True)
class PageText:
    url: str
    title: str
    text: str


def priority(url: str) -> int:
    for pattern, rank in PRIORITY:
        if pattern.search(url):
            return rank
    return 9


def visible_text(html: str) -> tuple[str, str]:
    tree = LexborHTMLParser(html)
    for node in tree.css("script, style, noscript, svg, nav, footer, [data-chat-widget]"):
        node.decompose()
    title_node = tree.css_first("title")
    title = title_node.text(strip=True) if title_node else ""
    main = tree.css_first("main") or tree.body
    if main is None:
        return title, ""
    blocks: list[str] = []
    for node in main.css("h1, h2, h3, h4, p, li, td, th, dt, dd, blockquote"):
        t = re.sub(r"\s+", " ", node.text(separator=" ", strip=True)).strip()
        if t and (not blocks or blocks[-1] != t):
            blocks.append(t)
    return title, "\n".join(blocks)


async def crawl_site(
    start_url: str, domain: str, fetcher: Fetcher, max_pages: int = MAX_PAGES
) -> list[PageText]:
    pages: list[PageText] = []
    seen: set[str] = set()
    frontier: list[str] = [start_url]
    async with fetcher.client() as client:
        while frontier and len(pages) < max_pages:
            frontier.sort(key=priority)
            url = clean_url(frontier.pop(0))
            if url in seen or not same_site(url, domain) or SKIP.search(url):
                continue
            seen.add(url)
            try:
                page = await fetcher.get(client, url)
            except ExternalCallError as exc:
                log.info("truth.crawl_failed", url=url, reason=exc.reason)
                continue
            if page.status >= 400 or "html" not in page.content_type:
                continue
            title, text = visible_text(page.html)
            if text:
                pages.append(PageText(url=page.url, title=title, text=text))
            sig = analyse_page(page.url, page.html)
            for link in sig.pricing_links + sig.support_links + sig.demo_links + sig.other_links:
                if link not in seen:
                    frontier.append(link)
    return pages
