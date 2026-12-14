# 10. Close sockets in CI and record by hand

Status: accepted, 2026-12-14

## Context

Tests that reach a live site fail when the site is slow, change when the site
changes, and hit a real server on every CI run. They also hide the fact that
nobody checked the response.

## Decision

`pytest-socket` disables sockets for the whole suite. Recording a fixture is a
deliberate command, `crease record <url>`, which goes through the full policy
gate and writes bytes plus metadata into `tests/fixtures/recorded/`.

Tests replay the recorded bytes. A test that needs the network marks itself and
says why.

## Consequences

- CI never sends a request to a third party.
- Fixtures have provenance: URL, time, policy hash, response hash.
- A stale fixture shows up as a failing expectation rather than a surprise.
