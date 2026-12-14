# 11. Gate releases on false accepts

Status: accepted, 2026-12-14

## Context

A scraper that returns 150 runs instead of 158 looks healthy. Dashboards stay
green, the data lands in the database, and nobody notices until a report is
wrong. A scraper that fails loudly costs an hour.

## Decision

The evaluation suite tracks how often Crease accepts a wrong extraction. A
release requires zero false accepts on the mutation suite and a matching total
on every field in the golden set.

Repairs that pass are flagged for a number of runs, and the flag travels with
the record.

## Consequences

- A repair that produces plausible but wrong output blocks the release.
- Completeness checks and domain rules carry real weight.
- Evaluation takes time to build and runs on every change, which is the point.
