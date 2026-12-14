# Spec 0001. Source policy

Status: draft, M0

A policy states what Crease may fetch from one source and how often. The fetcher
refuses to start without a valid policy, so a source cannot be scraped by
accident.

## Where it lives

`policies/<source_id>.yaml`, one file per source, version controlled. The loader
validates the file with Pydantic and hashes the canonical bytes. The first 12
characters of that hash become `policy_version`.

## Fields

| Field | Type | Required | Rule |
|---|---|---|---|
| `source_id` | str | yes | `[a-z0-9_]+`, matches the filename |
| `display_name` | str | yes | Shown in reports |
| `enabled` | bool | yes | `false` skips the source without deleting its policy |
| `kind` | enum | yes | `html`, `bulk`, `api` |
| `base_url` | URL | yes | Only this host may be contacted |
| `terms_url` | URL or null | yes | Null only for local fixtures |
| `terms_retrieved_at` | date | yes | Refuse when older than 180 days |
| `terms_notes` | str | yes | Quote the relevant sentence |
| `license` | str or null | yes | SPDX or licence name when known |
| `attribution` | str or null | yes | Required when the licence asks for it |
| `robots_verdict` | enum | yes | `allow`, `deny`, `unknown`. Only `allow` runs |
| `robots_sha256` | str or null | no | Hash of the robots.txt we judged, for provenance |
| `allow_paths` | list[glob] | yes | Non-empty |
| `deny_paths` | list[glob] | no | Deny wins over allow |
| `max_requests_per_run` | int | yes | 1 to 10000 |
| `max_requests_per_day` | int | yes | >= `max_requests_per_run` |
| `min_delay_ms` | int | yes | >= 1000 unless host is loopback |
| `concurrency` | int | yes | Fixed at 1 for v1 |
| `max_redirects` | int | yes | 0 to 3 |
| `max_response_bytes` | int | yes | <= 10_000_000 |
| `user_agent` | str | yes | Names Crease and carries a contact URL |

## Refusal rules

The loader returns a typed error and the runner exits non-zero when:

1. The file is missing or fails schema validation.
2. `enabled` is false (reported as skipped, not an error).
3. `robots_verdict` is not `allow`.
4. `terms_retrieved_at` is more than 180 days old.
5. `license` is null while `terms_url` is null, unless the host is loopback.
6. `min_delay_ms` is below 1000 for a non-loopback host.

## Gate rules

Every request, including each redirect hop, must pass:

1. Scheme is `https`, or `http` with a loopback host.
2. Host equals the host in `base_url`.
3. Path matches at least one `allow_paths` glob.
4. Path matches no `deny_paths` glob.
5. Resolved address is public. Loopback passes only for the fixture host;
   private, link-local and metadata ranges are refused.

A refused request raises `PolicyViolation` and records a `policy_blocked`
failure. It does not retry.

## Example

```yaml
source_id: fixture_site
display_name: Crease fixture site
enabled: true
kind: html
base_url: http://127.0.0.1:8765
terms_url: null
terms_retrieved_at: 2026-12-14
terms_notes: Generated from Cricsheet data inside this repository. No third party.
license: null
attribution: null
robots_verdict: allow
robots_sha256: null
allow_paths: ["/index.html", "/matches/*"]
deny_paths: []
max_requests_per_run: 20
max_requests_per_day: 100
min_delay_ms: 0
concurrency: 1
max_redirects: 1
max_response_bytes: 2000000
user_agent: "crease/0.1 (+https://github.com/Utkarsh736/crease)"
```

## Acceptance criteria

- A policy missing `robots_verdict` fails to load and names the field.
- A policy dated 200 days ago refuses to run and reports the expiry.
- A URL outside `allow_paths` raises `PolicyViolation` before a socket opens.
- A redirect from an allowed path to a denied path raises `PolicyViolation`.
- Changing one byte of the file changes `policy_version`.
