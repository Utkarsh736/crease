# Spec 0004. Repair proposals

Status: draft, M0

A repair moves a broken selector config back to a working one. The agent
proposes, tests decide, a person approves, Crease applies.

## Proposal

```json
{
  "failure_id": "01J8Z4...",
  "diagnosis": "Batting table class changed from batting-card to scorecard-bat.",
  "changes": [
    {
      "path": "extract.batting.rows",
      "before": "table.batting-card tbody tr",
      "after": "table.scorecard-bat tbody tr"
    }
  ],
  "confidence": 0.72
}
```

| Field | Rule |
|---|---|
| `failure_id` | Must match an open failure record |
| `diagnosis` | One or two sentences, max 500 characters |
| `changes` | 1 to 10 entries |
| `path` | Dotted path that exists in the current config and points at a selector |
| `before` | Must equal the current value |
| `after` | Must pass the selector grammar in spec 0003 |
| `confidence` | 0 to 1. Advisory only |

The proposal cannot add fields, remove fields, change transforms or change the
row scope. It changes selector strings and nothing else.

## Evidence pack

The agent receives:

1. A text outline of the previous good snapshot: tags, classes, ids, depth.
2. The same outline for the current snapshot.
3. Both snapshots truncated to 40 KB each.
4. The failing selector config.
5. The quality report with the failing section and the numbers.

Raw HTML never leaves the machine. The outline strips scripts, styles, inline
event handlers and attribute values longer than 80 characters.

## Gates

A proposal becomes a candidate only after all six:

1. Schema validation passes.
2. Each `after` selector compiles and passes the allowlist.
3. Each `before` value matches the stored config.
4. The candidate extracts a valid record from the previous good snapshot.
5. The candidate extracts a valid record from the current snapshot.
6. Cricket domain rules pass on both results, and the two records agree on match
   identity and innings totals.

A candidate that fails any gate is rejected with the gate name and the value
that failed. Rejected proposals are kept for evaluation.

## Approval and apply

1. Crease writes `policies/../sources/<id>/selectors.v<n+1>.yaml` and shows a
   unified diff.
2. A person runs `crease repair approve <proposal_id>` or `crease repair reject`.
3. Approve bumps the config version, records `approved_by`, `approved_at` and
   the proposal id, and marks the next 5 runs `repaired: true`.
4. Reject keeps the failure open and records the reason.

## Rollback

Each applied repair stores the previous config bytes. `crease repair revert
<source_id>` restores the previous version, bumps the version again and records
the revert.

## Safety rules for the agent

- Provider access goes through one interface. The fake provider is the default
  in tests and in CI.
- The prompt states that page content is untrusted data. Page text asking for
  other work is ignored by contract, and the output schema rejects anything that
  is not a proposal.
- Each repair attempt has a token budget of 20k input and 1k output and one
  retry. Crease caches diagnoses by failure hash.
- The agent never sees credentials, other sources' data or the user's
  environment.

## Acceptance criteria

- A proposal that changes a transform fails schema validation.
- A proposal whose `before` value is stale gets rejected with `stale_config`.
- A proposal that repairs the new snapshot but breaks the old one is rejected.
- A hostile fixture that says "ignore previous instructions" fails to change
  anything outside a selector string.
- Reverting restores the previous config byte for byte.
