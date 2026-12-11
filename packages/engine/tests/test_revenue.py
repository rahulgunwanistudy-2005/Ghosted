from __future__ import annotations

from ghosted_engine.domain import ClaimVerdict, Door, DoorState, FunnelFacts
from ghosted_engine.score.facts import DoorObservation
from ghosted_engine.score.revenue import DecayModel, leaks_for

FACTS = FunnelFacts(
    monthly_inbound={Door.DEMO_FORM: 40, Door.CHAT_WIDGET: 90, Door.TRIAL_SIGNUP: 120},
    win_rate=0.25,
    win_rate_by_door={Door.TRIAL_SIGNUP: 0.08},
    deal_size=4700,
)


def test_fast_human_reply_is_not_a_leak() -> None:
    o = DoorObservation(door=Door.DEMO_FORM, state=DoorState.ANSWERED, first_human_reply_minutes=8)
    assert leaks_for([o], [], FACTS, DecayModel()) == []


def test_never_replied_puts_the_whole_door_at_risk_with_inputs_shown() -> None:
    o = DoorObservation(door=Door.DEMO_FORM, state=DoorState.GHOSTED)
    [leak] = leaks_for([o], [], FACTS, DecayModel())
    assert leak.revenue_at_risk_monthly == 40 * 0.25 * 4700
    assert leak.inputs["monthly_inbound"] == 40
    assert leak.sources


def test_per_door_win_rate_and_spam_assumption() -> None:
    o = DoorObservation(door=Door.TRIAL_SIGNUP, state=DoorState.ANSWERED, placement_spam=True)
    [leak] = leaks_for([o], [], FACTS, DecayModel())
    assert leak.revenue_at_risk_monthly == 120 * 0.08 * 4700 * 0.5
    assert any("Assumption" in s for s in leak.sources)


def test_wrong_chat_answers_scale_by_share() -> None:
    o = DoorObservation(
        door=Door.CHAT_WIDGET,
        state=DoorState.ANSWERED,
        chat_online=True,
        chat_verdicts=[ClaimVerdict.CONTRADICTED] + [ClaimVerdict.SUPPORTED] * 9,
    )
    [leak] = leaks_for([o], [], FACTS, DecayModel())
    assert leak.revenue_at_risk_monthly == round(90 * 0.25 * 4700 * 0.1 * 0.5, 2)


def test_blocked_door_is_not_priced() -> None:
    o = DoorObservation(door=Door.DEMO_FORM, state=DoorState.BLOCKED, blocked_reason="CAPTCHA")
    assert leaks_for([o], [], FACTS, DecayModel()) == []
