# 12. Let adapters declare capabilities

Status: accepted, 2026-12-14

## Context

Cricsheet is a zip archive. A scorecard page is an HTML document. An API returns
JSON. A single `fetch_match()` method fits none of them without lying about the
shape.

## Decision

An adapter declares the capabilities it supports:

```python
class SourceAdapter(Protocol):
    source_id: str
    capabilities: frozenset[Capability]

    def list_targets(self, cursor: str | None) -> list[Target]: ...
    def parse(self, payload: bytes, target: Target) -> ParsedRecord: ...
```

`Capability` covers `discovery`, `bulk_import` and `page_fetch`. The runner calls
only the operations an adapter declares.

## Consequences

- Cricsheet imports an archive without pretending to be a page fetcher.
- The runner can skip operations a source does not support instead of catching
  `NotImplementedError`.
- New source shapes fit without changing the interface.
