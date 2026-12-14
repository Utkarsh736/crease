# 7. Keep the pipeline synchronous

Status: accepted, 2026-12-14

## Context

Async code pays off for many concurrent requests. Crease fetches one source at a
time with one request in flight, because that is what sites tolerate. An async
pipeline would spread `await` through extraction, validation and storage for no
gain.

## Decision

The pipeline stays synchronous. The fetcher exposes one narrow interface. If a
source later needs concurrent requests inside its budget, an async fetcher
implementation slots in behind that interface.

## Consequences

- Tests and debugging stay simple.
- Concurrency has one home, so rate limiting cannot be bypassed by a second
  code path.
- Moving to async later touches the fetcher, not the pipeline.
