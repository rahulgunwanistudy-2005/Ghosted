"""BM25 retrieval over confirmed claims."""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from ghosted_engine.domain import Claim

_TOKEN = re.compile(r"[a-z0-9€$£]+")
STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "do",
        "does",
        "you",
        "your",
        "we",
        "our",
        "of",
        "to",
        "in",
        "on",
        "for",
        "and",
        "or",
        "with",
        "what",
        "how",
        "much",
        "can",
        "i",
        "my",
        "it",
        "this",
        "that",
        "be",
        "at",
        "by",
        "from",
        "as",
        "have",
        "has",
        "there",
        "any",
    ]
)
SYNONYMS = {
    "cost": "price",
    "costs": "price",
    "pricing": "price",
    "priced": "price",
    "eur": "€",
    "euro": "€",
    "euros": "€",
    "usd": "$",
    "dollars": "$",
    "seat": "seats",
    "user": "seats",
    "users": "seats",
    "refunds": "refund",
    "refunded": "refund",
    "money": "refund",
    "stored": "data",
    "hosted": "data",
    "located": "data",
    "location": "data",
    "region": "data",
    "servers": "data",
    "certified": "soc",
    "certification": "soc",
    "compliant": "soc",
    "audit": "soc",
    "integrations": "integrate",
    "integration": "integrate",
    "connects": "integrate",
    "connect": "integrate",
    "trial": "trial",
    "card": "credit",
    "hours": "support",
    "contract": "contract",
    "minimum": "contract",
    "term": "contract",
}


def tokens(text: str) -> list[str]:
    out = []
    for t in _TOKEN.findall(text.lower()):
        if t in STOP:
            continue
        out.append(SYNONYMS.get(t, t))
    return out


def retrieve(query: str, claims: list[Claim], k: int = 4) -> list[tuple[Claim, float]]:
    if not claims:
        return []
    corpus = [tokens(f"{c.topic} {c.text} {c.quote}") for c in claims]
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(tokens(query))
    ranked = sorted(zip(claims, scores, strict=True), key=lambda x: x[1], reverse=True)
    return [(c, float(s)) for c, s in ranked[:k] if s > 0]
