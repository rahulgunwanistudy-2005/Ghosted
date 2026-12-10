"""Deterministic numeric and plan-name checks. These run before any model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ghosted_engine.domain import Claim

CURRENCY = r"(?:€|\$|£|eur|usd|gbp)"
MONEY = re.compile(
    rf"(?:{CURRENCY}\s?(\d+(?:[.,]\d{{1,2}})?)|(\d+(?:[.,]\d{{1,2}})?)\s?{CURRENCY})", re.I
)
PERIOD = re.compile(r"(?:per|/|a|an|each)\s*(month|mo|year|yr|annum|annual)", re.I)
COUNT = re.compile(r"(\d+)[\s-]*(seats?|users?|days?|hours?|integrations?|months?)\b", re.I)
PLAN = re.compile(r"\b([A-Z][a-zA-Z]+)\s+plan\b")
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
    return "year" if m.group(1).lower() in ("year", "yr", "annum", "annual") else "month"


def counts(text: str) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for n, unit in COUNT.findall(text):
        out.setdefault(_UNIT[unit.lower()], set()).add(int(n))
    return out


def plans(text: str, known: set[str]) -> set[str]:
    found = {p.lower() for p in PLAN.findall(text)}
    lower = text.lower()
    found |= {k for k in known if re.search(rf"\b{re.escape(k)}\b", lower)}
    return found


def known_plans(claims: list[Claim]) -> set[str]:
    out: set[str] = set()
    for c in claims:
        out |= {p.lower() for p in PLAN.findall(c.text + " " + c.quote)}
    return out


def numeric_check(
    question: str, answer: str, candidates: list[Claim], all_claims: list[Claim]
) -> NumericFinding | None:
    """Return a finding only when the comparison is unambiguous: same plan (or a single
    plan in play), same unit, same billing period. Otherwise defer to the model."""
    names = known_plans(all_claims)
    context_plans = plans(question + " " + answer, names)
    ans_money = money(answer)
    ans_period = period(answer)
    ans_counts = counts(answer)

    for claim in candidates:
        claim_text = f"{claim.text} {claim.quote}"
        claim_plans = plans(claim_text, names)
        if claim_plans and context_plans and not (claim_plans & context_plans):
            continue
        if len(claim_plans) > 1:
            continue
        if ans_money:
            claim_money = money(claim_text)
            if claim_money and period(claim_text) == ans_period:
                if ans_money & claim_money:
                    return NumericFinding(
                        False, claim, f"price {sorted(ans_money)} matches the claim"
                    )
                return NumericFinding(
                    True,
                    claim,
                    f"answer says {sorted(ans_money)}, claim says {sorted(claim_money)}",
                )
        claim_counts = counts(claim_text)
        for unit, values in ans_counts.items():
            if unit in claim_counts:
                if values & claim_counts[unit]:
                    return NumericFinding(
                        False, claim, f"{unit} {sorted(values)} matches the claim"
                    )
                return NumericFinding(
                    True,
                    claim,
                    f"answer says {sorted(values)} {unit}, claim says {sorted(claim_counts[unit])} {unit}",
                )
    return None
