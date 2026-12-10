"""Northwind's chatbot: retrieval over its knowledge base, phrased by an open-weight model when
one is reachable (cached, temperature 0), otherwise the retrieved passage verbatim. In stale
scenarios the knowledge base is out of date on purpose."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ghosted_engine.errors import LLMNeedsReview, LLMUnavailable
from ghosted_engine.llm.gateway import LLMGateway, LLMRequest, wrap_untrusted
from pydantic import BaseModel

from ghosted_lab.content import DONT_KNOW, KbEntry

MIN_OVERLAP = 2
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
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
        "if",
    ]
)


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


class _Reply(BaseModel):
    reply: str


SYSTEM = (
    "You are the website chat assistant of Northwind Signals, a fictional B2B SaaS. Answer the "
    "visitor in one or two friendly sentences using ONLY the knowledge passages provided. Do not "
    "add facts that are not in the passages."
)


@dataclass
class Bot:
    kb: list[KbEntry]
    gateway: LLMGateway | None = None

    def retrieve(self, question: str) -> KbEntry | None:
        """Keyword-overlap retrieval: the entry sharing the most distinct words with the
        question, if it shares at least MIN_OVERLAP. Otherwise the bot says it does not know."""
        q = words(question)
        best = max(self.kb, key=lambda e: len(q & words(e.keywords)))
        return best if len(q & words(best.keywords)) >= MIN_OVERLAP else None

    async def answer(self, question: str) -> tuple[str, bool]:
        """Returns (answer, wants_handoff)."""
        entry = self.retrieve(question)
        if entry is None:
            return DONT_KNOW, True
        if self.gateway is None:
            return entry.passage, False
        try:
            result = await self.gateway.complete(
                LLMRequest(
                    task="northwind_bot",
                    system=SYSTEM,
                    user=f"Knowledge passage: {entry.passage}\nVisitor: {wrap_untrusted(question)}",
                    schema=_Reply,
                    contains_private_content=False,
                    run_kind="lab",
                    max_tokens=150,
                    example='{"reply": "Yes, we do. ..."}',
                )
            )
        except (LLMUnavailable, LLMNeedsReview):
            return entry.passage, False
        return result.value.reply.strip() or entry.passage, False
