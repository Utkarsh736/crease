# 2. Budget politeness per source

Status: accepted, 2026-12-14

## Context

A global rate limiter is easier to write. It also means a slow crawl of source A
delays source B, and a retry storm against one site eats the allowance of every
other site.

## Decision

Each source gets its own token bucket, daily counter and circuit breaker.
Counters persist in SQLite so a restart does not reset the allowance.

The pipeline may run sources one after another. Concurrency exists only inside
one source, and a source policy caps it, usually at one request in flight.

## Consequences

- Throughput grows by adding sources, not by pushing one site harder.
- The budget survives crashes and cron restarts.
- A distributed limiter would need shared state. That stays a later swap
  behind the same interface.
