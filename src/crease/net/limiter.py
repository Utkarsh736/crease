"""Request pacing and the circuit breaker.

One source gets one slot at a time. The limiter spaces requests by at least
`min_delay_ms` plus a little jitter, so traffic does not look like a metronome.
The breaker opens after repeated failures and refuses requests until the
cooldown ends.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

from crease.clock import Clock, Sleeper

DEFAULT_JITTER = 0.15
DEFAULT_BREAKER_THRESHOLD = 3
DEFAULT_COOLDOWN_SECONDS = 60.0
MAX_BACKOFF_SECONDS = 60.0


class CircuitOpen(Exception):
    """The breaker refused a request because the source keeps failing."""


class RateLimiter:
    def __init__(
        self,
        min_delay_ms: int,
        clock: Clock,
        sleeper: Sleeper,
        *,
        jitter: float = DEFAULT_JITTER,
        rng: random.Random | None = None,
    ) -> None:
        if jitter < 0:
            raise ValueError("jitter cannot be negative")
        self._interval = min_delay_ms / 1000.0
        self._jitter = jitter
        self._clock = clock
        self._sleeper = sleeper
        self._rng = rng if rng is not None else random.Random()
        self._next_at: datetime | None = None

    def wait(self) -> float:
        """Wait for the next slot. Returns the seconds spent waiting."""
        if self._interval <= 0:
            self._next_at = self._clock.now()
            return 0.0

        now = self._clock.now()
        delay = 0.0
        if self._next_at is not None:
            delay = max(0.0, (self._next_at - now).total_seconds())
        if delay > 0:
            self._sleeper.sleep(delay)

        gap = self._interval
        if self._jitter > 0:
            gap += self._rng.uniform(0.0, self._interval * self._jitter)
        self._next_at = self._clock.now() + timedelta(seconds=gap)
        return delay


class CircuitBreaker:
    def __init__(
        self,
        clock: Clock,
        *,
        threshold: int = DEFAULT_BREAKER_THRESHOLD,
        cooldown_seconds: float = DEFAULT_COOLDOWN_SECONDS,
    ) -> None:
        if threshold < 1:
            raise ValueError("threshold must be at least 1")
        self._clock = clock
        self._threshold = threshold
        self._cooldown = cooldown_seconds
        self._failures = 0
        self._opened_until: datetime | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_until is None:
            return False
        return self._clock.now() < self._opened_until

    def check(self) -> None:
        """Raise while the cooldown runs. After it ends, one trial gets through."""
        if self._opened_until is None:
            return
        now = self._clock.now()
        if now < self._opened_until:
            remaining = (self._opened_until - now).total_seconds()
            raise CircuitOpen(f"circuit open for another {remaining:.0f}s")
        self._opened_until = None

    def record_success(self) -> None:
        self._failures = 0
        self._opened_until = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_until = self._clock.now() + timedelta(seconds=self._cooldown)


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Turn a Retry-After header into seconds. Returns None when unusable."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.isdigit():
        return float(text)
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return max(0.0, (moment - now).total_seconds())


def exponential_backoff(
    attempt: int, *, base: float = 1.0, cap: float = MAX_BACKOFF_SECONDS
) -> float:
    """Seconds to wait before retry number `attempt`, counting from zero."""
    if attempt < 0:
        raise ValueError("attempt cannot be negative")
    return min(cap, base * float(2**attempt))
