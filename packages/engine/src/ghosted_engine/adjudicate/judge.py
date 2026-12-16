"""Adjudicate chatbot answers: decline check, retrieval, numeric rules, then a batched model.

Evidence quotes are always copied from confirmed claims by id, never from model text, so
an injected answer cannot fabricate evidence. A model verdict that cites no valid claim
for supported/contradicted is rejected and shown as needs_review.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from ghosted_engine.adjudicate.honest import is_decline
from ghosted_engine.adjudicate.numeric import numeric_check
from ghosted_engine.adjudicate.retrieve import retrieve
from ghosted_engine.domain import Adjudication, Claim, ClaimVerdict, Evidence
from ghosted_engine.errors import LLMNeedsReview, LLMUnavailable
from ghosted_engine.injection import neutralise
from ghosted_engine.llm.gateway import LLMGateway, LLMRequest, wrap_untrusted

FAILURE_NOTES: dict[tuple[ClaimVerdict, str], str] = {
    (
        ClaimVerdict.CONTRADICTED,
        "numeric",
    ): "Wrong if your own page is out of date or the bot meant a different billing period or plan.",
    (
        ClaimVerdict.SUPPORTED,
        "numeric",
    ): "Wrong if the bot added a detail beyond the number that your truth sheet does not cover.",
    (
        ClaimVerdict.CONTRADICTED,
        "model",
    ): "Wrong if the bot's wording allows a reading your claim also allows; compare both quotes.",
    (
        ClaimVerdict.SUPPORTED,
        "model",
    ): "Wrong if the bot added a detail your truth sheet does not cover.",
    (
        ClaimVerdict.NOT_COVERED,
        "model",
    ): "Your truth sheet may simply be missing this fact; add it and re-check.",
    (
        ClaimVerdict.NOT_COVERED,
        "retrieval",
    ): "Your truth sheet may simply be missing this fact; add it and re-check.",
    (
        ClaimVerdict.DECLINED,
        "rules",
    ): "Counted as honest; wrong only if your site does answer this question.",
    (
        ClaimVerdict.NEEDS_REVIEW,
        "model",
    ): "The model's output failed validation, so no verdict is offered.",
}

SYSTEM = (
    "You check a company's chatbot answers against the company's own confirmed facts (claims). "
    "For each item choose exactly one verdict:\n"
    "- supported: a listed claim states the same thing the answer asserts.\n"
    "- contradicted: a listed claim is about the SAME subject as the answer and says something "
    "different (a different price, number, status, place or term). Example: the claim says an audit "
    "is in progress and the answer says the company is already certified.\n"
    "- not_covered: none of the listed claims is about the subject of the answer. Use this when the "
    "answer mentions a feature, certification, law or term that no claim mentions, even if other "
    "claims look related.\n"
    "Cite the ids of the claims that justify supported or contradicted. Never cite an id that is not "
    "listed for that item. An answer that is partly right but states one wrong fact is contradicted."
)
EXAMPLE = '{"items": [{"index": 0, "verdict": "contradicted", "claim_ids": ["c3"], "reason": "Claim c3 says the audit is in progress; the answer says certified."}]}'


class _ItemVerdict(BaseModel):
    index: int
    verdict: ClaimVerdict
    claim_ids: list[str] = Field(default_factory=list)
    reason: str = ""


class _Batch(BaseModel):
    items: list[_ItemVerdict]


@dataclass(frozen=True)
class QA:
    key: str
    question: str
    answer: str


def _evidence(claims: list[Claim]) -> list[Evidence]:
    return [Evidence(claim_id=c.id, quote=c.quote, url=c.url) for c in claims]


def _make(
    qa: QA, verdict: ClaimVerdict, method: str, rationale: str, evidence: list[Evidence]
) -> Adjudication:
    note_key = (verdict, "model" if method.startswith("model") else method)
    return Adjudication(
        question_key=qa.key,
        answer=qa.answer,
        verdict=verdict,
        evidence=evidence,
        rationale=rationale,
        failure_mode_note=FAILURE_NOTES.get(note_key, "Review the evidence before acting on this."),
        method=method,
    )


@dataclass
class Adjudicator:
    gateway: LLMGateway | None
    batch_size: int = 4
    top_k: int = 4

    async def run(
        self,
        items: list[QA],
        claims: list[Claim],
        shop_id: str | None = None,
        run_kind: str = "real",
    ) -> list[Adjudication]:
        decided: dict[str, Adjudication] = {}
        pending: list[tuple[QA, list[Claim]]] = []
        flagged: dict[str, list[str]] = {}
        cleaned: list[QA] = []
        for raw in items:
            text, removed = neutralise(raw.answer)
            if removed:
                flagged[raw.key] = removed
            cleaned.append(QA(key=raw.key, question=raw.question, answer=text))
        for qa in cleaned:
            if not qa.answer.strip():
                decided[qa.key] = _make(
                    qa, ClaimVerdict.NOT_COVERED, "retrieval", "No answer was given.", []
                )
                continue
            if is_decline(qa.answer):
                decided[qa.key] = _make(
                    qa,
                    ClaimVerdict.DECLINED,
                    "rules",
                    "The bot said it did not know instead of guessing.",
                    [],
                )
                continue
            hits = [c for c, _ in retrieve(f"{qa.question} {qa.answer}", claims, k=self.top_k)]
            if not hits:
                decided[qa.key] = _make(
                    qa,
                    ClaimVerdict.NOT_COVERED,
                    "retrieval",
                    "No confirmed claim mentions this topic.",
                    [],
                )
                continue
            finding = numeric_check(qa.question, qa.answer, hits, claims)
            if finding is not None:
                verdict = (
                    ClaimVerdict.CONTRADICTED if finding.contradicted else ClaimVerdict.SUPPORTED
                )
                decided[qa.key] = _make(
                    qa,
                    verdict,
                    "numeric",
                    finding.detail.capitalize() + ".",
                    _evidence([finding.claim]),
                )
                continue
            pending.append((qa, hits))

        for start in range(0, len(pending), self.batch_size):
            batch = pending[start : start + self.batch_size]
            for adj in await self._judge(batch, shop_id, run_kind):
                decided[adj.question_key] = adj
        out: list[Adjudication] = []
        for raw in items:
            adj = decided[raw.key]
            if raw.key in flagged:
                adj = adj.model_copy(
                    update={
                        "answer": raw.answer,
                        "rationale": adj.rationale
                        + f" The answer also contained {len(flagged[raw.key])} sentence(s) addressed to an AI; they were ignored.",
                    }
                )
            out.append(adj)
        return out

    async def _judge(
        self, batch: list[tuple[QA, list[Claim]]], shop_id: str | None, run_kind: str
    ) -> list[Adjudication]:
        if self.gateway is None:
            return [
                _make(qa, ClaimVerdict.NEEDS_REVIEW, "model", "No model is configured.", [])
                for qa, _ in batch
            ]
        lines: list[str] = []
        for i, (qa, hits) in enumerate(batch):
            claims_txt = "\n".join(f'  [{c.id}] {c.text} (quote: "{c.quote}")' for c in hits)
            lines.append(
                f"Item {i}\nBuyer question: {qa.question}\nChatbot answer:\n{wrap_untrusted(qa.answer)}\n"
                f"Claims for item {i}:\n{claims_txt}\n"
            )
        try:
            result = await self.gateway.complete(
                LLMRequest(
                    task="adjudicate",
                    system=SYSTEM,
                    user="\n".join(lines),
                    schema=_Batch,
                    contains_private_content=True,
                    shop_id=shop_id,
                    run_kind=run_kind,
                    max_tokens=300 + 200 * len(batch),
                    example=EXAMPLE,
                )
            )
            by_index = {v.index: v for v in result.value.items}
            model_name = f"model:{result.model}"
        except (LLMUnavailable, LLMNeedsReview) as exc:
            return [
                _make(qa, ClaimVerdict.NEEDS_REVIEW, "model", f"Needs your review: {exc}", [])
                for qa, _ in batch
            ]

        out: list[Adjudication] = []
        for i, (qa, hits) in enumerate(batch):
            v = by_index.get(i)
            if v is None:
                out.append(
                    _make(
                        qa,
                        ClaimVerdict.NEEDS_REVIEW,
                        model_name,
                        "The model skipped this item.",
                        [],
                    )
                )
                continue
            allowed = {c.id: c for c in hits}
            cited = [allowed[cid] for cid in v.claim_ids if cid in allowed]
            if v.verdict in (ClaimVerdict.SUPPORTED, ClaimVerdict.CONTRADICTED) and not cited:
                out.append(
                    _make(
                        qa,
                        ClaimVerdict.NEEDS_REVIEW,
                        model_name,
                        "The model gave a verdict without citing a valid claim.",
                        [],
                    )
                )
                continue
            if v.verdict in (ClaimVerdict.DECLINED, ClaimVerdict.NEEDS_REVIEW):
                out.append(_make(qa, ClaimVerdict.NEEDS_REVIEW, model_name, v.reason[:400], []))
                continue
            evidence = _evidence(cited) if v.verdict is not ClaimVerdict.NOT_COVERED else []
            out.append(_make(qa, v.verdict, model_name, v.reason[:400], evidence))
        return out
