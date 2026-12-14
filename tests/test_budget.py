"""The daily allowance survives restarts and rolls over at midnight."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine

from crease.clock import FakeClock
from crease.storage.budget import BudgetExhausted, DailyBudget
from crease.storage.db import engine_for


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    created = engine_for(tmp_path)
    try:
        yield created
    finally:
        created.dispose()


def test_budget_starts_empty(engine: Engine) -> None:
    budget = DailyBudget(engine, "fixture_site", 5, FakeClock())

    assert budget.used() == 0
    assert budget.remaining() == 5
    assert budget.day() == "2026-01-01"


def test_consuming_requests_lowers_the_remainder(engine: Engine) -> None:
    budget = DailyBudget(engine, "fixture_site", 5, FakeClock())

    budget.consume()
    budget.consume(2)

    assert budget.used() == 3
    assert budget.remaining() == 2


def test_overspending_raises(engine: Engine) -> None:
    budget = DailyBudget(engine, "fixture_site", 2, FakeClock())
    budget.consume(2)

    with pytest.raises(BudgetExhausted, match="2 requests already used"):
        budget.consume()


def test_a_refused_request_does_not_consume(engine: Engine) -> None:
    budget = DailyBudget(engine, "fixture_site", 5, FakeClock())
    budget.consume(4)

    with pytest.raises(BudgetExhausted):
        budget.consume(2)

    assert budget.used() == 4


def test_the_count_survives_a_new_connection(tmp_path: Path) -> None:
    clock = FakeClock()
    first = engine_for(tmp_path)
    try:
        DailyBudget(first, "fixture_site", 5, clock).consume(3)
    finally:
        first.dispose()

    second = engine_for(tmp_path)
    try:
        budget = DailyBudget(second, "fixture_site", 5, clock)
        assert budget.used() == 3
        assert budget.remaining() == 2
    finally:
        second.dispose()


def test_a_new_day_starts_a_new_count(engine: Engine) -> None:
    clock = FakeClock()
    budget = DailyBudget(engine, "fixture_site", 5, clock)
    budget.consume(5)

    clock.advance(timedelta(days=1).total_seconds())

    assert budget.used() == 0
    assert budget.remaining() == 5


def test_prune_drops_old_days(engine: Engine) -> None:
    clock = FakeClock()
    budget = DailyBudget(engine, "fixture_site", 5, clock)
    budget.consume(1)

    clock.advance(timedelta(days=100).total_seconds())
    removed = budget.prune(keep_days=90)

    assert removed == 1


def test_limit_must_be_positive(engine: Engine) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        DailyBudget(engine, "fixture_site", 0, FakeClock())


def test_count_must_be_positive(engine: Engine) -> None:
    budget = DailyBudget(engine, "fixture_site", 5, FakeClock())

    with pytest.raises(ValueError, match="at least 1"):
        budget.consume(0)
