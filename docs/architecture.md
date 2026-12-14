# Architecture

Crease collects cricket match data from permitted sources, checks it against
cricket rules, notices when a source changes shape, and lets a constrained agent
propose a repair. A person approves the repair before it takes effect.

The harness owns the collecting. `cricket-core` owns the cricket domain models
and the Cricsheet parser, and Crease pins it by version.

## Pipeline

```
policy gate -> fetcher -> snapshot -> extractor -> normalizer -> validator -> store
                  |                       |
                  |                       +--> quality report -> failure -> repair agent
                  +--> rate limiter, budget, circuit breaker, egress guard
```

Every stage is a plain function or a small class with one dependency. The
fetcher is the only place that touches the network. Everything after it reads
bytes from disk, so the whole pipeline runs offline in tests.

## Modules

| Module | Responsibility |
|---|---|
| `crease.net.policy` | Load and validate a source policy, refuse stale or missing ones |
| `crease.net.gate` | Allowlist check on the URL and on each redirect hop |
| `crease.net.safety` | Resolve DNS, refuse private, loopback and metadata addresses |
| `crease.net.limiter` | Per-source token bucket, jittered delay, `Retry-After` |
| `crease.net.budget` | Daily request counters that survive a restart |
| `crease.net.fetcher` | Conditional GET, byte cap, timeout, circuit breaker |
| `crease.extract.engine` | Interpret a selector config and build records |
| `crease.sources.*` | One adapter per source, declaring its capabilities |
| `crease.ingest.pipeline` | Move a target through fetch, extract, validate, store |
| `crease.storage.*` | SQLite repositories, snapshot store, migrations |
| `crease.monitoring.*` | Failure classification, quality report, source health |
| `crease.agents.repair` | Diagnose a failure and propose a selector diff |
| `crease.evaluation.*` | Fixture mutations, metrics, adapter conformance |

## Contracts

Four documents in `specs/` define the boundaries. Write them before code.

1. `0001-source-policy.md`: what a source is allowed to do.
2. `0002-run-and-failure.md`: what happened during a run and how we classify it.
3. `0003-selector-config.md`: the data the extractor interprets and the agent edits.
4. `0004-repair-proposal.md`: how a repair moves from proposal to applied.

## Runtime shape

One process. `crease` runs a source for a set of targets, writes the results,
and exits. A cron entry calls it. A lock file keeps two runs from overlapping.
SQLite holds records and run history. Snapshots live on disk, addressed by
SHA-256.

Vertical scale means adding sources, each with its own budget. The politeness
layer caps requests per source, so throughput grows by adding sources rather
than by hitting one site harder.

## Where the agent sits

The agent runs only for failures classified as structural: changed markup,
missing fields, failing domain rules. Network and access failures get retries or
a quarantine, never a repair attempt.

The agent reads a text outline of the changed HTML, the previous selector
config, the old snapshot and the validation errors. It returns a JSON proposal
that edits selector strings. Crease validates the proposal against the config
schema, runs it on the old and new snapshots, then checks the cricket rules. A
person approves the diff before Crease writes it.

Crease never executes generated code.

## Threats and controls

| Threat | Control |
|---|---|
| Server-side request forgery | Path allowlist, DNS check, private range block, redirect re-check |
| Prompt injection through page text | HTML arrives as an outline, output is schema validated, selectors are allowlisted |
| Silent bad data | Domain validation, false accept rate as a release gate, provenance per record |
| Unbounded storage | Content addressing, compression, retention rule |
| Credential leaks | Keys live in the environment, logs redact query strings |
| Supply chain | Lockfile, pinned actions, `pip-audit` in CI |

## What Crease does not do

Crease does not rotate user agents, proxies or IPs, does not solve CAPTCHAs and
does not touch authenticated or paywalled pages. A source that blocks automated
clients gets quarantined and reported. The harness stops at the wall.
