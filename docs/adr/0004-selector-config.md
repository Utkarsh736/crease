# 4. Drive extraction from a selector config

Status: accepted, 2026-12-14

## Context

An LLM can rewrite Python extraction code. That gives it the ability to delete
files, import libraries and loop forever. Reviewing a generated diff for safety
costs more than writing the extractor.

## Decision

Each adapter owns a `selectors.yaml`. The config names the fields Crease needs
and gives a CSS selector or a small transformation for each. `crease.extract`
interprets the config and returns records.

The interpreter supports a fixed set of selector shapes and transforms. It
rejects anything outside that set at load time.

## Consequences

- A repair is a text diff a person can read in seconds.
- The config has a version, so every extracted record can cite it.
- Some extractions need code. Those become adapter-specific parsers, not
  agent output.
- The config schema becomes a contract, documented in `specs/0003`.
