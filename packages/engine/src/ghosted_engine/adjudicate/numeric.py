"""Deterministic numeric and plan-name checks. These run before any model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ghosted_engine.adjudicate.retrieve import retrieve
from ghosted_engine.domain import Claim

CURRENCY = r"(?:€|\$|£|eur|usd|gbp)"
MONEY = re.compile(
    rf"(?:{CURRENCY}\s?(\d+(?:[.,]\d{{1,2}})?)|(\d+(?:[.,]\d{{1,2}})?)\s?{CURRENCY})", re.I
)
PERIOD = re.compile(
    r"(?:(?:per|/|a|an|each)\s*(month|mo|year|yr|annum|annual))|\b(monthly|annually|yearly)\b", re.I
)
COUNT = re.compile(r"(\d+)[\s-]*(seats?|users?|days?|hours?|integrations?|months?)\b", re.I)
PLAN = re.compile(r"\b([A-Z][a-zA-Z]+)\s+plan\b")
NOT_PLAN_NAMES = {
    "every",
    "each",
    "any",
    "this",
    "that",
    "your",
    "our",
    "the",
    "which",
    "what",
    "a",
    "one",
}
_UNIT = {
    "seat": "seats",
    "seats": "seats",
    "user": "seats",
    "users": "seats",
    "day": "days",
    "days": "days",
    "hour": "hours",
    "hours": "hours",
    "integration": "integrations",
    "integrations": "integrations",
    "month": "months",
    "months": "months",
}


@dataclass(frozen=True)
class NumericFinding:
    contradicted: bool
    claim: Claim
    detail: str


def money(text: str) -> set[float]:
    out: set[float] = set()
    for a, b in MONEY.findall(text):
        raw = (a or b).replace(",", ".")
        try:
            out.add(float(raw))
        except ValueError:
            continue
    return out


def period(text: str) -> str | None:
    m = PERIOD.search(text)
    if not m:
        return None
    word = (m.group(1) or m.group(2)).lower()
    return "year" if word in ("year", "yr", "annum", "annual", "annually", "yearly") else "month"


def counts(text: str) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for n, unit in COUNT.findall(text):
        out.setdefault(_UNIT[unit.lower()], set()).add(int(n))
    return out


def plans(text: str, known: set[str]) -> set[str]:
    found = {p.lower() for p in PLAN.findall(text)} - NOT_PLAN_NAMES
    lower = text.lower()
    found |= {k for k in known if re.search(rf"\b{re.escape(k)}\b", lower)}
    return found


def known_plans(claims: list[Claim]) -> set[str]:
    out: set[str] = set()
    for c in claims:
        out |= {p.lower() for p in PLAN.findall(c.text + " " + c.quote)} - NOT_PLAN_NAMES
    return out


SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


def _compare(
    segment: str, seg_plans: set[str], claim: Claim, names: set[str]
) -> NumericFinding | None:
    claim_text = f"{claim.text} {claim.quote}"
    claim_plans = plans(claim_text, names)
    if len(claim_plans) > 1:
        return None
    if claim_plans and seg_plans and not (claim_plans & seg_plans):
        return None
    if claim_plans and not seg_plans:
        return None
    seg_money, seg_counts = money(segment), counts(segment)
    claim_money = money(claim_text)
    if seg_money and claim_money and period(claim_text) == period(segment):
        if seg_money & claim_money:
            return NumericFinding(False, claim, f"price {sorted(seg_money)} matches the claim")
        return NumericFinding(
            True, claim, f"answer says {sorted(seg_money)}, claim says {sorted(claim_money)}"
        )
    claim_counts = counts(claim_text)
    for unit, values in seg_counts.items():
        if unit in claim_counts:
            if values & claim_counts[unit]:
                return NumericFinding(False, claim, f"{unit} {sorted(values)} matches the claim")
            return NumericFinding(
                True,
                claim,
                f"answer says {sorted(values)} {unit}, claim says {sorted(claim_counts[unit])} {unit}",
            )
    return None


def _comparable(segment: str, claim: Claim) -> bool:
    text = f"{claim.text} {claim.quote}"
    if money(segment) and money(text):
        return True
    return bool(set(counts(segment)) & set(counts(text)))


def _same_topic(question: str, segment: str, candidates: list[Claim]) -> list[Claim]:
    """Numbers are only comparable within one topic: a 30-day refund window says nothing about
    a 14-day trial. The comparable claim that best matches the question and sentence sets it."""
    pool = [c for c in candidates if _comparable(segment, c)]
    ranked = [c for c, _ in retrieve(f"{question} {segment}", candidates, k=len(candidates))]
    best = next((c for c in ranked if c in pool), None)
    if best is None:
        return pool
    topic = best.topic
    return [c for c in pool if c.topic == topic] if topic != "general" else pool


def numeric_check(
    question: str, answer: str, candidates: list[Claim], all_claims: list[Claim]
) -> NumericFinding | None:
    """Compare each sentence of the answer with claims about the same plan, unit and billing
    period. Any contradiction wins over matches elsewhere in the answer, because a correct
    Starter price must not excuse a wrong Growth price. Ambiguous cases defer to the model."""
    names = known_plans(all_claims)
    question_plans = plans(question, names)
    contradicted: NumericFinding | None = None
    supported: NumericFinding | None = None
    for segment in (s for s in SENTENCE.split(answer) if s.strip()):
        if not money(segment) and not counts(segment):
            continue
        seg_plans = plans(segment, names) or question_plans
        for claim in _same_topic(question, segment, candidates):
            finding = _compare(segment, seg_plans, claim, names)
            if finding is None:
                continue
            if finding.contradicted and contradicted is None:
                contradicted = finding
            elif not finding.contradicted and supported is None:
                supported = finding
            break
    return contradicted or supported
