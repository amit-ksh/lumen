# ADR-0040: Bounded local incident evidence bundle

- Status: Accepted for local implementation
- Date: 2026-11-17
- Issues: MG-070; FR-014

## Decision

Use explicit minimized typed fact projections, case/tenant/purpose-scoped HMAC
aliases and a separate local citation map, as defined in
[the design](../superpowers/specs/2026-11-17-local-evidence-bundle-design.md).
Reuse authorized selected evidence reads in the existing authenticated transaction
while existing authority/head locks serialize positive evidence and human writers. Bound selected facts,
serialized bytes, request budgets, statements and the domain transaction.

## Consequences

The local endpoint works with AI off and never enables provider egress. No extra domain connection or isolation policy is introduced. Content SHA256 is not independent
provenance. No new schema, secret, dependency, detection predicate or role privilege.
External provider, unsafe claim rejection, human-review UI and release gates remain
retained and require their own actual evidence. Never forward the local UUID map
or unrestricted existing DTOs to a provider. See ADR-0005/0008/0025 and
[AI safety](../13-ai-safety.md).


Rollback of the optional local bundle must retain the shared selected-evidence
integrity fixes. Disable/remove only the new route/consumer/modules as appropriate
and regenerate its public contracts; preserve original admission, reason, time and
pinned-revision guards in existing investigation reads. Reverting the whole change
would restore known evidence-integrity defects. No stored bundle or schema needs
conversion. The unused additional proof purpose is harmless to existing sessions.
