"""Daily request counters.

The allowance lives in SQLite, keyed by source and UTC day. A restart in the
middle of a cron window keeps the count, so a retry loop cannot spend a week's
allowance in an hour.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import Column, Engine, Integer, MetaData, String, Table, delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from crease.clock import Clock

RETENTION_DAYS = 90

_METADATA = MetaData()
BUDGET = Table(
    "request_budget",
    _METADATA,
    Column("source_id", String(64), primary_key=True),
    Column("day", String(10), primary_key=True),
    Column("count", Integer, nullable=False),
)


class BudgetExhausted(Exception):
    """The source has spent its allowance for the day."""


class DailyBudget:
    def __init__(self, engine: Engine, source_id: str, limit: int, clock: Clock) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self._engine = engine
        self._source_id = source_id
        self._limit = limit
        self._clock = clock

    @property
    def limit(self) -> int:
        return self._limit

    def day(self) -> str:
        return self._clock.now().date().isoformat()

    def used(self) -> int:
        statement = select(BUDGET.c.count).where(
            BUDGET.c.source_id == self._source_id,
            BUDGET.c.day == self.day(),
        )
        with self._engine.connect() as connection:
            value = connection.execute(statement).scalar_one_or_none()
        return int(value or 0)

    def remaining(self) -> int:
        return max(0, self._limit - self.used())

    def consume(self, count: int = 1) -> None:
        """Reserve requests, or raise when the allowance is short."""
        if count < 1:
            raise ValueError("count must be at least 1")

        day = self.day()
        if self.remaining() < count:
            raise BudgetExhausted(
                f"{self._source_id}: {self._limit} requests already used on {day}"
            )

        statement = sqlite_insert(BUDGET).values(source_id=self._source_id, day=day, count=count)
        statement = statement.on_conflict_do_update(
            index_elements=["source_id", "day"],
            set_={"count": BUDGET.c.count + count},
            where=BUDGET.c.count + count <= self._limit,
        )
        with self._engine.begin() as connection:
            result = connection.execute(statement)
            if result.rowcount != 1:
                raise BudgetExhausted(
                    f"{self._source_id}: {self._limit} requests already used on {day}"
                )

    def prune(self, keep_days: int = RETENTION_DAYS) -> int:
        """Delete counters older than `keep_days`. Returns rows removed."""
        cutoff = (self._clock.now() - timedelta(days=keep_days)).date().isoformat()
        with self._engine.begin() as connection:
            result = connection.execute(delete(BUDGET).where(BUDGET.c.day < cutoff))
            return int(result.rowcount)
