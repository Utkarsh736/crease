# 9. Inject the clock and the sleeper

Status: accepted, 2026-12-14

## Context

Retry and rate limit code reads the time and waits. Tests that use the real
clock take minutes and flake on loaded machines.

## Decision

Rate limiting, backoff and circuit breaking take `Clock` and `Sleeper` objects
as constructor arguments. Production passes the system implementations. Tests
pass a fake that records waits and jumps time.

## Consequences

- A 30 second backoff test runs in microseconds.
- Tests assert the delay, not just that a retry happened.
- Every component that needs time declares it, which keeps hidden globals out
  of the pipeline.
