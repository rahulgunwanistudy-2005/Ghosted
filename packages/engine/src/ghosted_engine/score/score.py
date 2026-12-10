"""Door scores and the overall Ghosting Score. The formula is data, shown in the UI."""

from __future__ import annotations

from ghosted_engine.domain import ClaimVerdict, Door, DoorScore, DoorState, ReplyKind
from ghosted_engine.score.facts import DoorObservation

SPEED_BANDS: list[tuple[float, int, str]] = [
    (5, 40, "within 5 minutes"),
    (60, 30, "within 1 hour"),
    (24 * 60, 15, "within 24 hours"),
    (72 * 60, 5, "within 72 hours"),
]

FORMULA = {
    "demo_form": "accepted 20 + speed of first reply 0-40 + a person replied 20 + booking link works 10 + clean follow-ups 10",
    "sales_inbox": "delivered 20 + speed of first reply 0-40 + a person replied 20 + reply answers the question 20",
    "support_inbox": "delivered 20 + speed of first reply 0-40 + a person replied or resolved 40",
    "chat_widget": "online 20 + accurate answers 0-50 + honest 'I don't know' 10 + human handoff works 20",
    "trial_signup": "completes 30 + verification email speed 0-30 + lands in inbox 25 + link works 15",
    "overall": "weighted mean of door scores; weights are your monthly inbound per door, or equal if you gave none",
}


def speed_points(minutes: float | None, scale: int = 40) -> tuple[int, str]:
    if minutes is None:
        return 0, "no reply within the window"
    for limit, points, label in SPEED_BANDS:
        if minutes <= limit:
            return round(points * scale / 40), label
    return 0, "after the window"


def _hygiene(o: DoorObservation) -> int:
    return 0 if o.marketing_without_unsubscribe else 10


def score_door(o: DoorObservation) -> DoorScore:
    c: dict[str, int] = {}
    if o.state in (DoorState.BLOCKED, DoorState.NOT_FOUND, DoorState.FAILED):
        why = o.blocked_reason or (
            "door not found" if o.state is DoorState.NOT_FOUND else "door could not be tested"
        )
        return DoorScore(
            door=o.door,
            score=0,
            state=o.state,
            first_reply_minutes=None,
            reply_kind=None,
            components={},
            explanation=f"Not scored: {why}.",
        )

    human = o.first_human_reply_minutes is not None or ReplyKind.HUMAN in o.reply_kinds
    if o.door is Door.DEMO_FORM:
        c["accepted"] = 20 if o.submitted else 0
        c["speed"], speed_label = speed_points(o.first_reply_minutes)
        c["person_replied"] = 20 if human else 0
        c["booking_link"] = 10 if o.booking_link_ok else 0
        c["follow_up_hygiene"] = _hygiene(o)
    elif o.door is Door.SALES_INBOX:
        c["delivered"] = 0 if o.bounced else 20
        c["speed"], speed_label = speed_points(o.first_reply_minutes)
        c["person_replied"] = 20 if human else 0
        c["answers_question"] = 20 if o.answered_question else 0
    elif o.door is Door.SUPPORT_INBOX:
        c["delivered"] = 0 if o.bounced else 20
        c["speed"], speed_label = speed_points(o.first_reply_minutes)
        c["person_or_resolved"] = 40 if human else 0
    elif o.door is Door.CHAT_WIDGET:
        verdicts = o.chat_verdicts
        c["online"] = 20 if o.chat_online else 0
        judged = [v for v in verdicts if v is not ClaimVerdict.NEEDS_REVIEW]
        good = sum(v in (ClaimVerdict.SUPPORTED, ClaimVerdict.DECLINED) for v in judged)
        bad = sum(v is ClaimVerdict.CONTRADICTED for v in judged)
        c["accurate_answers"] = max(0, round(50 * good / len(judged)) - 5 * bad) if judged else 0
        c["honest_unknown"] = 10 if ClaimVerdict.DECLINED in verdicts else 0
        c["handoff"] = 20 if o.chat_handoff_ok else 0
        speed_label = "chat"
    else:
        c["completes"] = 30 if o.submitted else 0
        c["verification_speed"], speed_label = speed_points(o.first_reply_minutes, scale=30)
        c["inbox_not_spam"] = 25 if o.placement_spam is False else 0
        c["link_works"] = 15 if o.verification_link_ok else 0

    total = max(0, min(100, sum(c.values())))
    if o.door is Door.CHAT_WIDGET:
        n = len(o.chat_verdicts)
        bad = sum(v is ClaimVerdict.CONTRADICTED for v in o.chat_verdicts)
        explanation = (
            f"{bad} of {n} answers contradicted your own site."
            if o.chat_online
            else "Widget was offline."
        )
    elif o.first_reply_minutes is None:
        explanation = "No reply within the watch window."
    else:
        kind = o.first_reply_kind.value.replace("_", " ") if o.first_reply_kind else "unknown"
        explanation = f"First reply {speed_label} ({kind})."
    state = o.state if o.state is not DoorState.WATCHING else DoorState.GHOSTED
    return DoorScore(
        door=o.door,
        score=total,
        state=state,
        first_reply_minutes=o.first_reply_minutes,
        reply_kind=o.first_reply_kind,
        components=c,
        explanation=explanation,
    )


def ghosting_score(scores: list[DoorScore], weights: dict[Door, float]) -> tuple[int, str]:
    scored = [s for s in scores if s.components]
    if not scored:
        return 0, "No door could be scored."
    w = {s.door: weights.get(s.door, 0.0) for s in scored}
    if sum(w.values()) <= 0:
        w = {s.door: 1.0 for s in scored}
        basis = "equal weights (no monthly volumes given)"
    else:
        basis = "weighted by your monthly inbound per door"
    total = sum(s.score * w[s.door] for s in scored) / sum(w.values())
    return round(total), basis
