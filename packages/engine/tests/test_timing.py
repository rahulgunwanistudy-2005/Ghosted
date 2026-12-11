from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from ghosted_engine.clock import CompressedClock, RealClock
from ghosted_engine.shop.inbound import reply_time
from ghosted_engine.shop.jobs import lab_sim_anchor

T0 = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)


def test_compressed_clock_round_trips() -> None:
    c = CompressedClock(anchor_real=T0, anchor_sim=T0, factor=1080)
    real = T0 + timedelta(seconds=10)
    assert c.from_real(real) == T0 + timedelta(hours=3)
    assert c.to_real(c.from_real(real)) == real
    assert c.real_seconds(72 * 3600) == pytest.approx(240.0)


def test_compression_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        CompressedClock(anchor_real=T0, anchor_sim=T0, factor=0)


def test_real_clock_is_identity() -> None:
    assert RealClock().from_real(T0) == T0


def test_reply_time_uses_date_header_when_plausible() -> None:
    sent, arrival = T0, T0 + timedelta(hours=2)
    t, src = reply_time(sent, arrival, T0 + timedelta(minutes=1))
    assert (t, src) == (T0 + timedelta(minutes=1), "date_header")


@pytest.mark.parametrize(
    ("header", "reason"),
    [
        (None, "missing"),
        (T0 + timedelta(hours=3), "after arrival"),
        (T0 - timedelta(hours=1), "long before the knock"),
        (datetime(2026, 12, 14, 8, 1), "naive"),
    ],
)
def test_reply_time_falls_back_to_arrival(header: datetime | None, reason: str) -> None:
    arrival = T0 + timedelta(hours=2)
    t, src = reply_time(T0, arrival, header)
    assert (t, src) == (arrival, "arrival"), reason


def test_small_skew_before_knock_is_clamped_to_knock() -> None:
    t, src = reply_time(T0, T0 + timedelta(hours=1), T0 - timedelta(minutes=2))
    assert (t, src) == (T0, "date_header")


def test_lab_anchor_is_next_monday_9_paris() -> None:
    wednesday = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
    anchor = lab_sim_anchor(wednesday)
    assert anchor == datetime(2026, 12, 14, 8, 0, tzinfo=UTC)
    monday_morning = datetime(2026, 12, 14, 7, 0, tzinfo=UTC)
    assert lab_sim_anchor(monday_morning) == datetime(2026, 12, 21, 8, 0, tzinfo=UTC)
