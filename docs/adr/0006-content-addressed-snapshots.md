# 6. Address snapshots by content hash

Status: accepted, 2026-12-14

## Context

Snapshots are the evidence for every repair. They also grow without limit if
each run writes a new file for an unchanged page.

## Decision

Store snapshots compressed, named by the SHA-256 of the response body. The run
record stores the hash, the source, the URL and the fetch time.

Retention: keep every snapshot for 30 days, then keep only the ones referenced
by a failure or a repair.

## Consequences

- Unchanged pages cost one hash and no new file.
- A failed run can point at the exact bytes it saw.
- Deleting a snapshot needs a check against references first.
- The store can move to object storage behind the same interface.
