"""Tests for the time seams."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from crease.clock import FakeClock, FakeSleeper, SystemClock


def test_fake_clock_starts_at_a_fixed_instant() -> None:
    clock = FakeClock()

    assert clock.now() == datetime(2026, 1, 1, tzinfo=UTC)


def test_fake_clock_advances_without_real_time() -> None:
    clock = FakeClock()
    start = clock.now()

    clock.advance(90)

    assert clock.now() - start == timedelta(seconds=90)


def test_fake_sleeper_records_the_wait_and_moves_the_clock() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    start = clock.now()

    sleeper.sleep(1.5)
    sleeper.sleep(0.25)

    assert sleeper.waits == [1.5, 0.25]
    assert clock.now() - start == timedelta(seconds=1.75)


def test_system_clock_is_utc_aware() -> None:
    now = SystemClock().now()

    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)
