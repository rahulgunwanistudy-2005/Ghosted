"""Assemble the shop report from stored evidence. Pure functions over loaded rows."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ghosted_engine.domain import (
    DOOR_LABELS,
    Adjudication,
    ClaimVerdict,
    CoverageGap,
    Door,
    DoorScore,
    DoorState,
    FixDraft,
    FunnelFacts,
    Leak,
    ReplyKind,
)
from ghosted_engine.score.facts import DoorObservation
from ghosted_engine.score.revenue import DecayModel, _fmt_minutes
from ghosted_engine.score.score import FORMULA, ghosting_score, score_door
from ghosted_engine.store.models import ChatTurn, DoorRun, MessageRow, PredictionRow, VerdictRow


class PredictionCheck(BaseModel):
    door: Door
    predicted_minutes: float | None
    predicted_outcome: str
    actual_minutes: float | None
    actual_outcome: str
    gap_note: str


class ShopReport(BaseModel):
    generated_at: datetime
    ghosting_score: int
    score_basis: str
    formula: dict[str, str]
    doors: list[DoorScore]
    predictions: list[PredictionCheck]
    leaks: list[Leak]
    fixes: list[FixDraft]
    coverage_gaps: list[CoverageGap]
    totals: dict[str, float] = Field(default_factory=dict)
    decay: DecayModel


def _minutes(a: datetime | None, b: datetime | None) -> float | None:
    if a is None or b is None:
        return None
    return round((b - a).total_seconds() / 60, 1)


def observe(
    run: DoorRun, messages: list[MessageRow], turns: list[ChatTurn], verdicts: list[VerdictRow]
) -> DoorObservation:
    door = Door(run.door)
    facts: dict[str, Any] = dict(run.facts or {})
    kinds = [ReplyKind(m.kind) for m in messages]
    first_reply = _minutes(run.knocked_at_sim, run.first_reply_at_sim)
    first_human = _minutes(run.knocked_at_sim, run.first_human_reply_at_sim)
    marketing_no_unsub = sum(
        1
        for m in messages
        if m.kind == ReplyKind.MARKETING.value and not m.headers.get("list-unsubscribe")
    )
    obs = DoorObservation(
        door=door,
        state=DoorState(run.state),
        blocked_reason=run.blocked_reason,
        found=run.state != DoorState.NOT_FOUND.value,
        submitted=bool(facts.get("submitted")),
        bounced=bool(facts.get("bounced")),
        first_reply_minutes=first_reply,
        first_reply_kind=ReplyKind(run.first_reply_kind) if run.first_reply_kind else None,
        first_human_reply_minutes=first_human,
        reply_kinds=kinds,
        booking_link_ok=facts.get("booking_link_ok"),
        answered_question=facts.get("answered_question"),
        follow_ups=max(0, len([m for m in messages if m.kind != ReplyKind.BOUNCE.value]) - 1),
        marketing_without_unsubscribe=marketing_no_unsub,
        unsubscribe_present=any(m.headers.get("list-unsubscribe") for m in messages)
        if messages
        else None,
        placement_spam=(
            any(m.placement == "spam" for m in messages)
            if any(m.placement != "unknown" for m in messages)
            else None
        ),
        dmarc_pass=(all(m.auth.get("dmarc") == "pass" for m in messages) if messages else None),
        verification_link_ok=facts.get("verification_link_ok"),
    )
    if door is Door.CHAT_WIDGET:
        obs.chat_online = facts.get("online")
        effective = []
        for v in verdicts:
            verdict = (
                v.override_verdict
                if v.challenge_decision == "override" and v.override_verdict
                else v.verdict
            )
            effective.append(ClaimVerdict(verdict))
        obs.chat_verdicts = effective
        obs.chat_handoff_ok = facts.get("handoff_ok")
        obs.chat_handoff_minutes = facts.get("handoff_minutes")
        if obs.state is DoorState.ANSWERED or obs.chat_online:
            obs.submitted = True
        del turns
    if door is Door.TRIAL_SIGNUP:
        obs.first_reply_minutes = first_reply
    return obs


AUTOMATED = frozenset({ReplyKind.AUTO_REPLY, ReplyKind.BOT, ReplyKind.MARKETING})


def outcome_label(o: DoorObservation) -> str:
    if o.state in (DoorState.BLOCKED, DoorState.NOT_FOUND, DoorState.FAILED):
        return o.state.value.replace("_", " ")
    if o.door is Door.CHAT_WIDGET:
        if not o.chat_online:
            return "offline"
        bad = sum(v is ClaimVerdict.CONTRADICTED for v in o.chat_verdicts)
        return f"{bad} wrong answer{'s' if bad != 1 else ''}" if bad else "accurate answers"
    if o.bounced:
        return "bounced"
    if o.first_human_reply_minutes is not None:
        return "human reply"
    if o.first_reply_kind is not None:
        return f"{o.first_reply_kind.value.replace('_', ' ')} only"
    return "no reply"


def prediction_checks(
    preds: list[PredictionRow], obs: dict[Door, DoorObservation]
) -> list[PredictionCheck]:
    out: list[PredictionCheck] = []
    for p in preds:
        door = Door(p.door)
        o = obs.get(door)
        if o is None:
            continue
        actual_minutes = (
            o.first_human_reply_minutes if door is not Door.TRIAL_SIGNUP else o.first_reply_minutes
        )
        actual = outcome_label(o)
        if o.state in (DoorState.BLOCKED, DoorState.NOT_FOUND, DoorState.FAILED):
            note = "Not tested, so there is nothing to compare."
        elif p.expected_reply_minutes is not None and actual_minutes is None:
            expected = _fmt_minutes(p.expected_reply_minutes)
            note = (
                f"You expected a person within {expected}. Only an automated message came."
                if o.first_reply_kind in AUTOMATED and not o.bounced
                else f"You expected a reply within {expected}. None came."
            )
        elif p.expected_reply_minutes is not None and actual_minutes is not None:
            ratio = actual_minutes / max(p.expected_reply_minutes, 1)
            note = (
                f"{ratio:.0f}x slower than you expected."
                if ratio >= 2
                else "Faster than you expected."
                if ratio < 0.8
                else "About what you expected."
            )
        else:
            note = "No time prediction made."
        out.append(
            PredictionCheck(
                door=door,
                predicted_minutes=p.expected_reply_minutes,
                predicted_outcome=p.expected_outcome,
                actual_minutes=actual_minutes,
                actual_outcome=actual,
                gap_note=note,
            )
        )
    return out


def coverage_gaps(
    runs: list[DoorRun],
    obs: list[DoorObservation],
    plan_doors: list[str],
    transport_trusts_placement: bool,
    seed_configured: bool,
) -> list[CoverageGap]:
    gaps: list[CoverageGap] = []
    for r in runs:
        if r.state == DoorState.BLOCKED.value:
            gaps.append(
                CoverageGap(
                    door=Door(r.door),
                    what=f"{DOOR_LABELS[Door(r.door)]} could not be tested",
                    why=r.blocked_reason or "blocked",
                )
            )
        elif r.state == DoorState.FAILED.value:
            gaps.append(
                CoverageGap(
                    door=Door(r.door),
                    what=f"{DOOR_LABELS[Door(r.door)]} run failed",
                    why=r.error or "unknown error",
                )
            )
        elif r.state == DoorState.NOT_FOUND.value:
            gaps.append(
                CoverageGap(
                    door=Door(r.door),
                    what=f"No {DOOR_LABELS[Door(r.door)].lower()} found",
                    why="Nothing to knock on; absence is not a pass.",
                )
            )
    for d in Door:
        if d.value not in plan_doors:
            gaps.append(
                CoverageGap(
                    door=d,
                    what=f"{DOOR_LABELS[d]} not in the approved plan",
                    why="Excluded when the plan was approved.",
                )
            )
    if not transport_trusts_placement and not seed_configured:
        gaps.append(
            CoverageGap(
                door=Door.TRIAL_SIGNUP,
                what="Inbox or spam placement",
                why="No Gmail seed inbox is configured, so placement is unknown, not 'inbox'.",
            )
        )
    gaps.append(
        CoverageGap(
            door=None,
            what="Outlook placement",
            why="Only a Gmail seed is used; Outlook filtering can differ.",
        )
    )
    for o in obs:
        if (
            o.door is Door.CHAT_WIDGET
            and o.chat_online
            and any(v is ClaimVerdict.NEEDS_REVIEW for v in o.chat_verdicts)
        ):
            n = sum(v is ClaimVerdict.NEEDS_REVIEW for v in o.chat_verdicts)
            gaps.append(
                CoverageGap(
                    door=Door.CHAT_WIDGET,
                    what=f"{n} chatbot answer{'s' if n > 1 else ''} without a verdict",
                    why="The model's output failed validation; review these by hand.",
                )
            )
        if o.door is Door.CHAT_WIDGET and o.chat_verdicts and o.chat_handoff_ok is None:
            gaps.append(
                CoverageGap(
                    door=Door.CHAT_WIDGET,
                    what="Human handoff",
                    why="The bot never offered a handoff, so it was not tested.",
                )
            )
    return gaps


def build_report(
    *,
    now: datetime,
    observations: list[DoorObservation],
    predictions: list[PredictionRow],
    facts: FunnelFacts,
    decay: DecayModel,
    leaks: list[Leak],
    fixes: list[FixDraft],
    gaps: list[CoverageGap],
) -> ShopReport:
    best: dict[Door, DoorScore] = {}
    for o in observations:
        sc = score_door(o)
        if o.door not in best or sc.score < best[o.door].score:
            best[o.door] = sc
    scores = [best[d] for d in Door if d in best]
    total, basis = ghosting_score(scores, facts.monthly_inbound)
    by_door = {o.door: o for o in observations}
    return ShopReport(
        generated_at=now,
        ghosting_score=total,
        score_basis=basis,
        formula=FORMULA,
        doors=scores,
        predictions=prediction_checks(predictions, by_door),
        leaks=leaks,
        fixes=fixes,
        coverage_gaps=gaps,
        totals={
            "revenue_at_risk_monthly": round(sum(lk.revenue_at_risk_monthly for lk in leaks), 2)
        },
        decay=decay,
    )


def adjudications_from(verdicts: list[VerdictRow], turns: list[ChatTurn]) -> list[Adjudication]:
    answers = {t.question_key: t.answer for t in turns}
    out: list[Adjudication] = []
    for v in verdicts:
        if v.subject_type != "chat_answer":
            continue
        verdict = (
            ClaimVerdict(v.override_verdict)
            if v.challenge_decision == "override" and v.override_verdict
            else ClaimVerdict(v.verdict)
        )
        evidence = (
            v.evidence if verdict in (ClaimVerdict.CONTRADICTED, ClaimVerdict.SUPPORTED) else []
        )
        if verdict in (ClaimVerdict.CONTRADICTED, ClaimVerdict.SUPPORTED) and not evidence:
            continue
        out.append(
            Adjudication.model_validate(
                {
                    "question_key": v.subject_key,
                    "answer": answers.get(v.subject_key, ""),
                    "verdict": verdict,
                    "evidence": evidence,
                    "rationale": v.rationale,
                    "failure_mode_note": v.failure_mode_note,
                    "method": v.method,
                }
            )
        )
    return out
