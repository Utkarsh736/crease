"""SQLite engine and schema migrations.

Every schema change ships as an Alembic migration. `open_engine` upgrades the
database to head before handing out a connection, so a fresh checkout and an
old database both end up on the current schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
DATABASE_NAME = "crease.db"


def sqlite_url(path: Path) -> str:
    return f"sqlite+pysqlite:///{path}"


def alembic_config(url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", url)
    return config


def upgrade(url: str) -> None:
    command.upgrade(alembic_config(url), "head")


def _set_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@contextmanager
def open_engine(data_dir: Path) -> Iterator[Engine]:
    """Upgrade the database in `data_dir` and yield a ready engine."""
    engine = engine_for(data_dir)
    try:
        yield engine
    finally:
        engine.dispose()


def engine_for(data_dir: Path) -> Engine:
    """Upgrade the database and return an engine the caller closes."""
    data_dir.mkdir(parents=True, exist_ok=True)
    url = sqlite_url(data_dir / DATABASE_NAME)
    upgrade(url)
    engine = create_engine(url)
    event.listen(engine, "connect", _set_pragmas)
    return engine
