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
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_DIGIT = re.compile(r"\d")
MIN_WORDS = 5
MAX_RULE_WORDS = 45
RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "security",
        re.compile(r"\b(soc ?2|iso ?27001|hipaa|pci|penetration test|pen test|encrypt\w*)\b", re.I),
    ),
    ("pricing", re.compile(r"(€|\$|£)\s?\d|\d\s?(€|eur|usd|gbp)\b", re.I)),
    ("trial", re.compile(r"\bfree trial\b|\bcredit card\b", re.I)),
    ("refunds", re.compile(r"\brefund", re.I)),
    (
        "data_location",
        re.compile(r"\b(data is stored|stored in|hosted in|data cent(re|er)s?|eu-\w+-\d)\b", re.I),
    ),
    ("integrations", re.compile(r"\b(integrat\w*|saml|sso|single sign-on)\b", re.I)),
    (
        "contract",
        re.compile(r"\b(minimum term|cancel\w* at any time|notice period|auto-?renew\w*)\b", re.I),
    ),
    ("support", re.compile(r"\bsupport\b.*\b(hours|available|24/7|respond|response time)\b", re.I)),
)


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


def _is_heading(text: str) -> bool:
    """Navigation labels and headings ('Support hours', 'Book a demo') are not claims."""
    return len(text.split()) < MIN_WORDS and not _DIGIT.search(text)


def rule_claims(page: PageText) -> list[ProposedClaim]:
    """Verbatim sentences that hit a buyer topic. Rules first, so a status like 'SOC 2 audit
    in progress' reaches the truth sheet even when the model skips it."""
    out: list[ProposedClaim] = []
    for block in page.text.split("\n"):
        for sentence in _SENTENCE.split(block.strip()):
            words = len(sentence.split())
            if words < MIN_WORDS or words > MAX_RULE_WORDS or "·" in sentence or "|" in sentence:
                continue
            for topic, pattern in RULES:
                if pattern.search(sentence):
                    out.append(
                        ProposedClaim(text=sentence, quote=sentence, url=page.url, topic=topic)
                    )
                    break
    return out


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
                if _is_heading(c.text) or _is_heading(c.quote):
                    continue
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
        covered = [_norm(c.quote).strip(" .") for c in claims if c.url == page.url]
        for rc in rule_claims(page):
            sentence = _norm(rc.quote)
            if _norm(rc.text) in seen or any(q and q in sentence for q in covered):
                continue
            seen.add(_norm(rc.text))
            claims.append(rc)
    return claims, problems
