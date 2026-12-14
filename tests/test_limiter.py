"""Pacing, the circuit breaker and retry timing."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import pytest

from crease.clock import FakeClock, FakeSleeper
from crease.net.limiter import (
    MAX_BACKOFF_SECONDS,
    CircuitBreaker,
    CircuitOpen,
    RateLimiter,
    exponential_backoff,
    parse_retry_after,
)


def test_zero_delay_never_waits() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    limiter = RateLimiter(0, clock, sleeper)

    limiter.wait()
    limiter.wait()

    assert sleeper.waits == []


def test_requests_are_spaced_by_the_minimum_delay() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    limiter = RateLimiter(1000, clock, sleeper, jitter=0.0)

    first = limiter.wait()
    second = limiter.wait()
    third = limiter.wait()

    assert first == 0.0
    assert second == pytest.approx(1.0)
    assert third == pytest.approx(1.0)


def test_jitter_stays_inside_the_band() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    limiter = RateLimiter(1000, clock, sleeper, jitter=0.2, rng=random.Random(7))

    limiter.wait()
    limiter.wait()
    limiter.wait()
    limiter.wait()

    assert all(1.0 <= wait <= 1.2 for wait in sleeper.waits)


def test_breaker_opens_after_the_threshold() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(clock, threshold=3, cooldown_seconds=60)

    breaker.record_failure()
    breaker.record_failure()
    breaker.check()
    breaker.record_failure()

    assert breaker.is_open is True
    with pytest.raises(CircuitOpen, match="circuit open"):
        breaker.check()


def test_breaker_lets_one_trial_through_after_the_cooldown() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(clock, threshold=2, cooldown_seconds=60)
    breaker.record_failure()
    breaker.record_failure()

    clock.advance(60)
    breaker.check()

    assert breaker.is_open is False


def test_failed_trial_reopens_the_breaker() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(clock, threshold=2, cooldown_seconds=30)
    breaker.record_failure()
    breaker.record_failure()

    clock.advance(30)
    breaker.check()
    breaker.record_failure()

    with pytest.raises(CircuitOpen):
        breaker.check()


def test_success_closes_the_breaker() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(clock, threshold=2, cooldown_seconds=30)
    breaker.record_failure()
    breaker.record_failure()
    clock.advance(30)
    breaker.check()

    breaker.record_success()
    breaker.check()

    assert breaker.is_open is False


def test_retry_after_accepts_seconds() -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    assert parse_retry_after("120", now) == 120.0


def test_retry_after_accepts_an_http_date() -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    assert parse_retry_after("Mon, 14 Dec 2026 12:02:00 GMT", now) == pytest.approx(120.0)


def test_retry_after_in_the_past_is_zero() -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    assert parse_retry_after("Mon, 14 Dec 2026 11:00:00 GMT", now) == 0.0


@pytest.mark.parametrize("value", [None, "", "soon"])
def test_retry_after_rejects_junk(value: str | None) -> None:
    assert parse_retry_after(value, datetime.now(UTC)) is None


def test_backoff_doubles_and_caps() -> None:
    assert exponential_backoff(0) == 1.0
    assert exponential_backoff(1) == 2.0
    assert exponential_backoff(3) == 8.0
    assert exponential_backoff(20) == MAX_BACKOFF_SECONDS


def test_backoff_rejects_negative_attempts() -> None:
    with pytest.raises(ValueError, match="negative"):
        exponential_backoff(-1)


def test_clock_and_sleeper_agree_on_time() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    started = clock.now()

    sleeper.sleep(30)

    assert clock.now() - started == timedelta(seconds=30)
