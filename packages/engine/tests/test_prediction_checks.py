import uuid

from ghosted_engine.domain import Door, DoorState, ReplyKind
from ghosted_engine.score.facts import DoorObservation
from ghosted_engine.shop.report import prediction_checks
from ghosted_engine.store.models import PredictionRow


def _pred(door: Door, minutes: float | None) -> PredictionRow:
    return PredictionRow(
        shop_id=uuid.uuid4(),
        door=door.value,
        expected_reply_minutes=minutes,
        expected_outcome="human_reply",
    )


def _note(obs: DoorObservation, minutes: float | None = 240.0) -> str:
    [check] = prediction_checks([_pred(obs.door, minutes)], {obs.door: obs})
    return check.gap_note


def test_silence_says_none_came() -> None:
    obs = DoorObservation(door=Door.SALES_INBOX, state=DoorState.GHOSTED)
    assert _note(obs) == "You expected a reply within 4.0 h. None came."


def test_auto_reply_without_a_person_is_not_called_silence() -> None:
    obs = DoorObservation(
        door=Door.SUPPORT_INBOX,
        state=DoorState.ANSWERED,
        first_reply_minutes=1.5,
        first_reply_kind=ReplyKind.AUTO_REPLY,
    )
    assert _note(obs) == "You expected a person within 4.0 h. Only an automated message came."


def test_blocked_door_is_not_compared() -> None:
    obs = DoorObservation(door=Door.DEMO_FORM, state=DoorState.BLOCKED, blocked_reason="CAPTCHA")
    [check] = prediction_checks([_pred(Door.DEMO_FORM, 60.0)], {Door.DEMO_FORM: obs})
    assert check.actual_outcome == "blocked"
    assert check.gap_note == "Not tested, so there is nothing to compare."
