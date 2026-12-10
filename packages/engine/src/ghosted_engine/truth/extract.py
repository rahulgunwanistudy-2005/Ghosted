"""Turn page text into atomic claims. Every claim must quote the page verbatim."""

from __future__ import annotations

import re

import structlog
from pydantic import BaseModel, Field

from ghosted_engine.domain import ProposedClaim
from ghosted_engine.errors import LLMNeedsReview, LLMUnavailable
from ghosted_engine.llm.gateway import LLMGateway, LLMRequest, wrap_untrusted
from ghosted_engine.truth.crawl import PageText

log = structlog.get_logger(__name__)

CHUNK_CHARS = 2800
TOPICS = (
    "pricing",
    "plans",
    "security",
    "integrations",
    "refunds",
    "data_location",
    "trial",
    "contract",
    "support",
    "general",
)


class ExtractedClaim(BaseModel):
    text: str = Field(description="One self-contained factual statement a buyer could ask about.")
    quote: str = Field(
        description="The exact sentence or phrase from the page that states it, copied verbatim."
    )
    topic: str


class ExtractedClaims(BaseModel):
    claims: list[ExtractedClaim]


SYSTEM = (
    "You extract the factual commitments a company makes about its own product from its own web page: "
    "prices, plan limits, security and compliance status, integrations, refund terms, data location, "
    "trial terms, contract length, support hours. One fact per claim. Include the plan name and unit "
    "in the claim text (for example 'Growth plan costs EUR 49 per seat per month'). Copy the quote "
    "verbatim from the page. Skip marketing adjectives, testimonials and anything not checkable. "
    f"Topic must be one of: {', '.join(TOPICS)}."
)

EXAMPLE = (
    '{"claims": [{"text": "Starter plan costs EUR 29 per seat per month", '
    '"quote": "Starter: \u20ac29 per seat per month.", "topic": "pricing"}]}'
)

_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s).strip().lower()


def chunk(text: str, size: int = CHUNK_CHARS) -> list[str]:
    out: list[str] = []
    current: list[str] = []
    length = 0
    for line in text.split("\n"):
        if length + len(line) > size and current:
            out.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    if current:
        out.append("\n".join(current))
    return out


def quote_on_page(quote: str, page_text: str) -> bool:
    q = _norm(quote).strip(" .\"'")
    return len(q) >= 3 and q in _norm(page_text)


async def extract_claims(
    pages: list[PageText], gateway: LLMGateway, shop_id: str | None = None, run_kind: str = "real"
) -> tuple[list[ProposedClaim], list[str]]:
    """Returns proposed claims and human-readable problems (chunks that need review)."""
    claims: list[ProposedClaim] = []
    problems: list[str] = []
    seen: set[str] = set()
    for page in pages:
        for part in chunk(page.text):
            user = f"Page: {page.title}\nURL: {page.url}\n\n{wrap_untrusted(part)}"
            try:
                result = await gateway.complete(
                    LLMRequest(
                        task="extract_claims",
                        system=SYSTEM,
                        user=user,
                        schema=ExtractedClaims,
                        contains_private_content=False,
                        shop_id=shop_id,
                        run_kind=run_kind,
                        max_tokens=1800,
                    )
                )
            except (LLMUnavailable, LLMNeedsReview) as exc:
                problems.append(f"{page.url}: extraction needs your review ({exc})")
                continue
            for c in result.value.claims:
                if not quote_on_page(c.quote, page.text):
                    log.info("truth.quote_not_on_page", url=page.url, quote=c.quote[:80])
                    continue
                key = _norm(c.text)
                if key in seen:
                    continue
                seen.add(key)
                topic = c.topic if c.topic in TOPICS else "general"
                claims.append(
                    ProposedClaim(
                        text=c.text.strip(), quote=c.quote.strip(), url=page.url, topic=topic
                    )
                )
    return claims, problems
