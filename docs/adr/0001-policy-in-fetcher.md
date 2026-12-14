# 1. Enforce source policy inside the fetcher

Status: accepted, 2026-12-14

## Context

A source policy describes what Crease may fetch from a site: paths, request
budget, delay, licence, attribution. If adapters call HTTP clients directly,
each adapter decides whether to honour it, and one rushed adapter costs us the
whole project's standing with a site.

## Decision

`crease.net.fetcher` is the only component that opens a socket. It loads a
`SourcePolicy` before the first request and refuses to run without one. Every
request and every redirect hop passes through `crease.net.gate`.

Adapters receive a fetch result or a raised error. They never receive an HTTP
client.

## Consequences

- Adapters are testable with recorded bytes and no network.
- Adding a source means writing a policy file, which forces the terms review.
- A policy bug blocks a source instead of letting traffic through.
- Bulk sources need their own path through the same gate, not an exception.
