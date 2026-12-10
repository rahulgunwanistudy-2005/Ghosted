"""Revenue at risk per leak. Every figure is an estimate built from the founder's own inputs
and published response-time studies; every assumption is named and editable."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ghosted_engine.domain import DOOR_LABELS, ClaimVerdict, Door, DoorScore, FunnelFacts, Leak
from ghosted_engine.score.facts import DoorObservation

HBR = "Oldroyd, McElheran & Elkington, 'The Short Life of Online Sales Leads', HBR, March 2011 (figures as cited by RevenueHero, 2024: https://www.revenuehero.io/blog/b2b-lead-response-times)"
CLAY = "Clay, 'We asked 6,346 companies for a demo. Most never wrote back.', Sept 2026: https://www.clay.com/blog/claygent-experiment-speed-to-lead"


class DecayModel(BaseModel):
    """Relative odds of qualifying a lead by first-response time, fast response = 1.0.
    Defaults: within 1 hour = 1; HBR reports ~7x lower odds an hour later and ~60x lower
    after 24 hours. Editable by the founder."""

    within_1h: float = Field(default=1.0, ge=0, le=1)
    within_24h: float = Field(default=round(1 / 7, 3), ge=0, le=1)
    after_24h: float = Field(default=round(1 / 60, 3), ge=0, le=1)
    never: float = Field(default=0.0, ge=0, le=1)
    acts_on_wrong_answer: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Assumption, no published source: share of buyers who act on a wrong chatbot answer.",
    )
    never_finds_spam: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Assumption, no published source: share of signups who never find a verification email in spam.",
    )

    def multiplier(self, minutes: float | None) -> float:
        if minutes is None:
            return self.never
        if minutes <= 60:
            return self.within_1h
        if minutes <= 24 * 60:
            return self.within_24h
        return self.after_24h


def _base(facts: FunnelFacts, door: Door) -> tuple[float, dict[str, float]]:
    n = facts.monthly_inbound.get(door, 0.0)
    rate = facts.win_rate_for(door)
    inputs = {
        "monthly_inbound": n,
        "win_rate_fast_reply": rate,
        "deal_size": facts.deal_size,
    }
    return n * rate * facts.deal_size, inputs


def leaks_for(
    obs: list[DoorObservation], scores: list[DoorScore], facts: FunnelFacts, decay: DecayModel
) -> list[Leak]:
    leaks: list[Leak] = []
    for o in obs:
        base, inputs = _base(facts, o.door)
        if o.door in (
            Door.DEMO_FORM,
            Door.SALES_INBOX,
            Door.SUPPORT_INBOX,
        ) and o.state.value not in ("blocked", "not_found", "failed"):
            t = o.first_human_reply_minutes
            m = decay.multiplier(t)
            if m >= 1.0:
                continue
            risk = base * (1 - m)
            if t is None:
                title = f"{_label(o.door)}: no person replied within the watch window"
            else:
                title = f"{_label(o.door)}: first human reply after {_fmt_minutes(t)}"
            leaks.append(
                Leak(
                    door=o.door,
                    title=title,
                    revenue_at_risk_monthly=round(risk, 2),
                    formula="monthly inbound × win rate (fast reply) × deal size (annual contract value) × (1 − response-time multiplier)",
                    inputs={**inputs, "response_time_multiplier": m},
                    sources=[HBR, CLAY],
                    severity=_severity(risk, base, m),
                )
            )
        if o.door is Door.CHAT_WIDGET and o.chat_verdicts:
            bad = sum(v is ClaimVerdict.CONTRADICTED for v in o.chat_verdicts)
            if bad:
                share = bad / len(o.chat_verdicts)
                risk = base * share * decay.acts_on_wrong_answer
                leaks.append(
                    Leak(
                        door=o.door,
                        title=f"Chat widget: {bad} answer{'s' if bad > 1 else ''} contradict{'s' if bad == 1 else ''} your own site",
                        revenue_at_risk_monthly=round(risk, 2),
                        formula="monthly chats × win rate × deal size (annual contract value) × share of answers contradicted × share who act on a wrong answer (assumption)",
                        inputs={
                            **inputs,
                            "share_contradicted": round(share, 3),
                            "acts_on_wrong_answer": decay.acts_on_wrong_answer,
                        },
                        sources=[
                            "Your confirmed truth sheet",
                            "Assumption: acts_on_wrong_answer has no published source",
                        ],
                        severity=_severity(risk, base, 1 - share),
                    )
                )
        if o.door is Door.TRIAL_SIGNUP and (o.placement_spam or (o.state.value == "ghosted")):
            spam = bool(o.placement_spam)
            factor = decay.never_finds_spam if spam else 1.0
            risk = base * factor
            title = (
                "Trial signup: verification email landed in spam"
                if spam
                else "Trial signup: no verification email arrived"
            )
            leaks.append(
                Leak(
                    door=o.door,
                    title=title,
                    revenue_at_risk_monthly=round(risk, 2),
                    formula="monthly signups × win rate × deal size (annual contract value) × share who never verify"
                    + (" (assumption)" if spam else ""),
                    inputs={**inputs, "share_never_verify": factor},
                    sources=["Seed inbox placement observed in this shop"]
                    + (["Assumption: never_finds_spam has no published source"] if spam else []),
                    severity=_severity(risk, base, 1 - factor),
                )
            )
    leaks.sort(key=lambda lk: (-lk.revenue_at_risk_monthly, -lk.severity))
    return leaks


def _severity(risk: float, base: float, m: float) -> int:
    if base <= 0:
        return 3 if m < 0.2 else 2
    share = risk / base
    return 3 if share >= 0.6 else 2 if share >= 0.25 else 1


def _label(door: Door) -> str:
    return DOOR_LABELS[door]


def _fmt_minutes(m: float) -> str:
    if m < 60:
        return f"{m:.0f} min"
    if m < 48 * 60:
        return f"{m / 60:.1f} h"
    return f"{m / 1440:.1f} days"
