"""Injected time. Engine code never calls datetime.now() directly.

A compressed clock maps real time onto simulated time so a 72-hour watch window
plays out in minutes in the Lab. Simulated time = anchor_sim + (real - anchor_real) * factor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol


def utcnow() -> datetime:
    return datetime.now(UTC)


class Clock(Protocol):
    def now(self) -> datetime: ...

    def from_real(self, real: datetime) -> datetime: ...

    def to_real(self, sim: datetime) -> datetime: ...

    def real_seconds(self, sim_seconds: float) -> float: ...


@dataclass(frozen=True)
class RealClock:
    def now(self) -> datetime:
        return utcnow()

    def from_real(self, real: datetime) -> datetime:
        return real

    def to_real(self, sim: datetime) -> datetime:
        return sim

    def real_seconds(self, sim_seconds: float) -> float:
        return sim_seconds


@dataclass(frozen=True)
class CompressedClock:
    anchor_real: datetime
    anchor_sim: datetime
    factor: float

    def __post_init__(self) -> None:
        if self.factor <= 0:
            raise ValueError("compression factor must be positive")

    def now(self) -> datetime:
        return self.from_real(utcnow())

    def from_real(self, real: datetime) -> datetime:
        return self.anchor_sim + (real - self.anchor_real) * self.factor

    def to_real(self, sim: datetime) -> datetime:
        return self.anchor_real + (sim - self.anchor_sim) / self.factor

    def real_seconds(self, sim_seconds: float) -> float:
        return sim_seconds / self.factor


@dataclass
class ManualClock:
    """Deterministic clock for tests and evals; advance it explicitly."""

    current: datetime = field(default_factory=lambda: datetime(2026, 12, 14, 9, 0, tzinfo=UTC))

    def now(self) -> datetime:
        return self.current

    def from_real(self, real: datetime) -> datetime:
        return real

    def advance(self, delta: timedelta) -> None:
        self.current = self.current + delta

    def to_real(self, sim: datetime) -> datetime:
        return sim

    def real_seconds(self, sim_seconds: float) -> float:
        return sim_seconds
