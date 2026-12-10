"""Token bucket per provider plus a daily request ceiling and a circuit breaker."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class TokenBucket:
    rate_per_minute: float
    capacity: float
    _tokens: float = field(init=False)
    _updated: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._updated = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        self._tokens = min(
            self.capacity, self._tokens + (now - self._updated) * self.rate_per_minute / 60.0
        )
        self._updated = now

    async def acquire(self, max_wait_s: float) -> bool:
        """Take one token, waiting up to max_wait_s. False means the caller should fall back."""
        async with self._lock:
            self._refill()
            if self._tokens >= 1:
                self._tokens -= 1
                return True
            wait = (1 - self._tokens) * 60.0 / self.rate_per_minute
            if wait > max_wait_s:
                return False
            await asyncio.sleep(wait)
            self._refill()
            self._tokens = max(0.0, self._tokens - 1)
            return True


@dataclass
class DailyCounter:
    limit: int
    _day: int = -1
    _count: int = 0

    def try_take(self) -> bool:
        day = int(time.time() // 86400)
        if day != self._day:
            self._day, self._count = day, 0
        if self._count >= self.limit:
            return False
        self._count += 1
        return True


@dataclass
class CircuitBreaker:
    failure_threshold: int = 3
    cooldown_s: float = 60.0
    _failures: int = 0
    _opened_at: float | None = None

    def allow(self) -> bool:
        if self._opened_at is None:
            return True
        if time.monotonic() - self._opened_at >= self.cooldown_s:
            self._opened_at = None
            self._failures = 0
            return True
        return False

    def success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def failure(self) -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._opened_at = time.monotonic()
