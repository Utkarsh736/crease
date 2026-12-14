# 3. Put cricket models in a published package

Status: accepted, 2026-12-14

## Context

Two projects need the same cricket vocabulary. Crease validates scraped
scorecards against it. The analytics repos read Cricsheet with it. Keeping two
copies of `Match` and its validation rules guarantees they drift.

## Decision

`cricket-core` is a separate package published to PyPI. It holds the Pydantic
models, the Cricsheet parser, the player and venue registry, and the domain
validation rules. Crease pins a minor version range.

Crease owns the harness contracts instead: policies, runs, snapshots, failures
and repairs. Neither project owns the other.

## Consequences

- Crease installs from PyPI, so a release is a real dependency upgrade.
- Contract tests in Crease catch a breaking change on upgrade.
- Domain rule fixes reach both projects through one changelog.
- Domain models must stay free of scraping concerns like selectors and HTML.
