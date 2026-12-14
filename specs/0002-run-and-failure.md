# Spec 0002. Runs and failures

Status: draft, M0

A run record answers what happened and why. The failure class decides what the
harness does next, so classification comes before any repair logic.

## RunRecord

| Field | Type | Note |
|---|---|---|
| `run_id` | uuid | Generated once per target attempt |
| `source_id` | str | From the policy |
| `target_ref` | str | Match URL or archive entry |
| `started_at` | datetime | UTC |
| `finished_at` | datetime or null | Null while running |
| `http_status` | int or null | Null when the request never left |
| `bytes_received` | int | 0 when nothing arrived |
| `snapshot_sha256` | str or null | Null on network failure |
| `selector_config_version` | str or null | Null when extraction never ran |
| `policy_version` | str | Always recorded |
| `outcome` | enum | `success`, `partial`, `failed`, `skipped` |
| `failure_class` | enum or null | Required when outcome is `failed` or `partial` |
| `failure_detail` | str or null | One line for reports, no stack trace |
| `record_id` | str or null | Link to the stored match |
| `repaired` | bool | True while a repaired config produced this record |

`partial` means some sections validated and others did not. Crease stores
nothing from a partial extraction until a person reviews it.

## Failure classes

| Class | Raised when | Retry | Eligible for repair |
|---|---|---|---|
| `network_timeout` | Connect or read timeout | yes, backoff | no |
| `network_dns` | Name resolution fails | yes, backoff | no |
| `http_4xx` | 400 to 499 except 429 | no | no |
| `http_429` | Rate limited | yes, `Retry-After` | no |
| `http_5xx` | 500 to 599 | yes, backoff | no |
| `policy_blocked` | Gate refused the request | no | no |
| `robots_denied` | Policy says deny | no | no |
| `structure_changed` | Required selector matched nothing | no | yes |
| `missing_fields` | Record built but required fields empty | no | yes |
| `domain_invalid` | Cricket rules rejected the record | no | yes |
| `duplicate` | Upsert found the same match with a different hash | no | no |
| `unknown` | Anything unclassified | no | no |

Only the three structural classes reach the repair agent. A blocked request
stops the source, and that is the intended behaviour.

## Classification order

Crease classifies with the first rule that matches:

1. Gate or policy refusal: `policy_blocked` or `robots_denied`.
2. No response: `network_dns`, then `network_timeout`.
3. Status 429: `http_429`. Other 4xx and 5xx classes follow the table.
4. HTML or archive parses but a required selector matches nothing:
   `structure_changed`.
5. Record exists with empty required fields, or fewer rows than the page shows:
   `missing_fields`.
6. Domain validation rejects the record: `domain_invalid`.
7. Otherwise `unknown`.

## Quality report

Every extraction writes one, stored with the run:

```
source   fixture_site
target   /matches/2024-01-07-ind-vs-aus.html
policy   3f9a1c02b7d4
config   7c21ab90e3f5
snapshot 5b0d9e...

match metadata     PASS
innings totals     PASS
batting rows       FAIL  0 rows, expected 11
bowling rows       PASS
runs consistency   FAIL  innings total 158 != 140 batting + 12 extras

outcome  failed
class    structure_changed
```

The report must name the numbers that disagree. "Validation failed" tells a
reader nothing.

## Acceptance criteria

- A selector that matches nothing yields `structure_changed`, not an exception.
- A 403 yields `http_4xx` and opens the circuit breaker for that source.
- A run that never resolves DNS yields `network_dns` and no snapshot hash.
- A record with 10 of 11 batting rows yields `missing_fields`, never `success`.
- A record that fails the runs total yields `domain_invalid` and stores nothing.
