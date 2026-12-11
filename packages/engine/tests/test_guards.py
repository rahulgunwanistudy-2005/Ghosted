from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from ghosted_engine.errors import DoorBlocked, GuardrailViolation
from ghosted_engine.guards.policy import (
    Allowlist,
    check_form_fields,
    require_cooldown,
    require_owner_verified,
    require_team_notice,
)

NOW = datetime(2026, 12, 14, 9, tzinfo=UTC)


def test_allowlist_keeps_browser_on_the_domain() -> None:
    a = Allowlist("acme.test")
    assert a.allows("https://acme.test/pricing")
    assert a.allows("https://app.acme.test/signup")
    assert not a.allows("https://evil.test/acme.test")
    assert not a.allows("https://acme.test.evil.test/")
    assert not a.allows("file:///etc/passwd")
    with pytest.raises(GuardrailViolation):
        a.require("https://other.test/")


def test_owner_and_team_notice_are_required() -> None:
    with pytest.raises(GuardrailViolation, match="owner_only"):
        require_owner_verified("pending", None)
    require_owner_verified("verified", NOW)
    with pytest.raises(GuardrailViolation, match="team_notice"):
        require_team_notice(acked=False)


def test_one_real_shop_per_week() -> None:
    with pytest.raises(GuardrailViolation, match="rate_limit"):
        require_cooldown(NOW - timedelta(days=3), NOW, 7)
    require_cooldown(NOW - timedelta(days=8), NOW, 7)
    require_cooldown(None, NOW, 7)


@pytest.mark.parametrize("field", ["card number", "credit card", "cc-number", "cvc", "iban"])
def test_payment_fields_block_the_door(field: str) -> None:
    with pytest.raises(DoorBlocked):
        check_form_fields(["name", "email", field])


def test_ordinary_lead_form_passes() -> None:
    check_form_fields(["first name", "email", "company", "team size", "message"])
