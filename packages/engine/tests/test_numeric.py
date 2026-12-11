from __future__ import annotations

import pytest
from ghosted_engine.adjudicate.numeric import numeric_check
from ghosted_engine.domain import Claim

CLAIMS = [
    Claim(
        id="c1",
        text="Growth plan costs €49 per seat per month.",
        quote="The Growth plan is €49 per seat per month.",
        url="u",
        topic="pricing",
    ),
    Claim(
        id="c2",
        text="Starter plan costs €29 per seat per month.",
        quote="Starter is €29 per seat per month.",
        url="u",
        topic="pricing",
    ),
    Claim(
        id="c3",
        text="Starter plan includes up to 10 seats.",
        quote="Starter includes up to 10 seats.",
        url="u",
        topic="plans",
    ),
]
PRICE_Q = "How much does the Growth plan cost per seat per month?"


def test_wrong_price_is_not_excused_by_a_right_one() -> None:
    f = numeric_check(
        PRICE_Q,
        "The Growth plan is €39 per seat per month. Starter is €29 per seat per month.",
        CLAIMS,
        CLAIMS,
    )
    assert f is not None
    assert f.contradicted
    assert "39" in f.detail


@pytest.mark.parametrize(
    "answer", ["It's €49 per seat per month.", "Growth: 49 EUR per seat per month"]
)
def test_matching_price_is_supported(answer: str) -> None:
    f = numeric_check(PRICE_Q, answer, CLAIMS, CLAIMS)
    assert f is not None
    assert not f.contradicted


def test_seat_counts_compare_within_plan() -> None:
    f = numeric_check(
        "How many seats are included on the Starter plan?",
        "Starter includes up to 5 seats.",
        CLAIMS,
        CLAIMS,
    )
    assert f is not None
    assert f.contradicted


def test_different_billing_period_defers_to_model() -> None:
    assert numeric_check(PRICE_Q, "Growth is €490 per year.", CLAIMS, CLAIMS) is None


def test_no_numbers_defers_to_model() -> None:
    assert numeric_check(PRICE_Q, "Please ask our sales team.", CLAIMS, CLAIMS) is None
