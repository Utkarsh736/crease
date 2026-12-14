# Crease

A harness that collects cricket match data from sources that allow it, checks the
result against cricket rules, and repairs its own selectors when a site changes.

Status: M0.5. The policy layer, egress guard, pacing, budget, fetcher and
snapshot store exist and pass 100 tests without opening a socket. The scraper
comes next.

## Why this exists

Every scraper breaks. A site renames a class, wraps a table in a new div, or
reorders a column, and the code that worked yesterday returns nothing. Most
projects fix that by hand, months later, after the data has been wrong for a
while.

Crease treats breakage as the normal case. Each source has a policy that says
what may be fetched. Each adapter has a selector config that says how to read a
page. When a required selector stops matching, the harness records the failure,
keeps the bytes it saw, and asks a language model to propose a new selector.
That proposal has to reproduce the old snapshot, extract the new one, and pass
cricket validation before a person can approve it.

The model never writes code. It edits a config file that the extractor
interprets, which keeps the blast radius at "a selector that fails tests".

## How a run works

```
policy gate -> fetcher -> snapshot -> extractor -> validator -> SQLite
                   |                        |
                   |                        +-> failure -> repair proposal
                   +-> per-source budget, delay, circuit breaker
```

The fetcher is the only component that opens a socket. It checks the policy
before the first request and re-checks every redirect hop. Everything after it
reads saved bytes, so the pipeline runs offline in tests.

## What Crease refuses to do

Crease does not rotate user agents or IPs, does not solve CAPTCHAs, and does not
touch authenticated or paywalled pages. Two of the sites people ask for first
answer 403 for `robots.txt` on a plain request, so they are not targets. A
source that blocks automated clients gets quarantined and reported, and the run
stops there.

The details and the probe commands are in
[docs/source-research.md](docs/source-research.md).

## Status

| Milestone | Scope | State |
|---|---|---|
| M0 | Contracts, ADRs, source research, CLI stub | done |
| M0.5 | Policy gate, rate limiter, budget, snapshot store | done |
| M1 | `cricket-core` models, Cricsheet parser, validators | planned |
| M2 | Fixture site and a deterministic scraper | planned |
| M3 | SQLite pipeline and idempotent upserts | planned |
| M4 | Failure classification and health reports | planned |
| M5 | Repair agent behind an approval gate | planned |
| M6 | Mutation suite and false accept gate | planned |
| M7 | A third source, if its terms allow it | planned |
| M8 | Scheduler, kill switch, reports | planned |

## Working on it

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```sh
uv sync
uv run crease --version
uv run crease doctor
uv run pytest
uv run ruff check .
uv run mypy
```

`doctor` loads every policy and reports what would run. A source without a
reviewed policy, or one whose terms review has expired, shows up as refused:

```
source        kind  policy        status
------------  ----  ------------  ------
cricsheet     bulk  1631c403e5a5  ready
fixture_site  html  44114d6ca264  ready
```

The test suite runs with sockets disabled. A test that needs the network marks
itself and says why. Recording a real page is a separate command, `crease
record`, which goes through the same policy gate as a live run.

## Layout

```
docs/       architecture, source research, ADRs
specs/      contracts written before code
src/crease  the harness
tests/      unit, integration and evaluation tests
```

## Docs

- [Architecture](docs/architecture.md)
- [Source research](docs/source-research.md)
- [Decisions](docs/adr/README.md)
- [Source policy](specs/0001-source-policy.md), [runs and failures](specs/0002-run-and-failure.md), [selector config](specs/0003-selector-config.md), [repair proposals](specs/0004-repair-proposal.md)

## Data and licences

Cricsheet data is used under the Open Data Commons Attribution License, with
the XML match data under CC BY 4.0. Any published output needs this notice:

> Contains information from [Cricsheet](https://cricsheet.org/), made available
> under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1.0/).

Crease ships under the MIT licence. Data collected from a source stays under
that source's licence, not this one.

## Licence

MIT. See [LICENSE](LICENSE).
