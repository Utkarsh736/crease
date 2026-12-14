# 8. Run migrations from the first table

Status: accepted, 2026-12-14

## Context

Failure detection arrives after the schema exists. It adds failure classes,
repair links and provenance columns. A project that edits `CREATE TABLE`
statements by hand loses local data on every change.

## Decision

Alembic manages the SQLite schema from the first commit. Each schema change
ships with a migration, and CI runs the migrations against an empty database.

## Consequences

- Local data survives schema changes.
- The migration history documents how the model grew.
- Moving to Postgres later reuses the same migrations with a new dialect.
