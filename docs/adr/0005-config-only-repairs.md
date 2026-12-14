# 5. Let the agent edit config, not code

Status: accepted, 2026-12-14

## Context

A page can contain text that reads like an instruction. Crease sends page
structure to an LLM, so that text reaches the model. Any output the model can
produce, the page can ask for.

## Decision

The agent returns a JSON proposal that changes selector strings only. Crease
checks the proposal against the config schema, compiles each selector, and runs
it on the old snapshot and the new one. A person approves the diff.

Crease never executes code from a model.

## Consequences

- The worst case for a hostile page is a bad selector that fails tests.
- Repairs cover renamed classes, moved wrappers and reordered rows. A site that
  removes data or changes access stays a failure.
- Some breakage needs a person. That is a correct outcome, not a gap.
