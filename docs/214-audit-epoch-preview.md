# Checkpoint 214 - Preview a verified audit epoch

[MG-066 and MG-056](22-issue-backlog.md) | [FR-018/019 and NFR-007/011/012](02-requirements-and-acceptance.md) | [ADR-0034](adr/ADR-0034-bounded-local-audit-verification.md)

Administrators can propose an age from 1 to 3650 days in Audit history. The read-only GET `/api/v1/audit/epoch-preview` shares the existing local verification budget and deadlines. It computes a UTC cutoff from the recorded check time. The full local chain must verify against the tenant's locked head within 10,000 entries. An invalid or incomplete check returns its verification evidence without a prefix. An empty chain or a young first event also yields an empty prefix with its verified head.

The eligible prefix starts at sequence 1 and ends before the first entry whose clock is after the cutoff. Every entry within the prefix has reached the proposed age, even when recorded clocks move backwards. The result records the last included sequence and hash, the greatest included timestamp and the first sequence that falls after the cutoff. A later suffix append can update the observed head while leaving the eligible prefix unchanged. The browser checks the requested age, current tenant, verification bound and exact cutoff and sequence relationships before displaying evidence.

Dependency counts cover eight foreign-key history relationships, including investigation history and durable identity, configuration, device and positive-evidence records. Seven additional counts flag retained events that older recovery paths locate through their action or resource. Treat these event counts as conservative leads for reviewing the underlying relationships. An epoch seal requires exact evidence of linked history. All audit events in the prefix still form part of local ordered verification and recovery lineage.

The read-only review uses schema 0043 and ADR-0034 local-chain assurance. Separate approval and recovery evidence govern sealing and retention changes. Independent anchoring remains MG-088.

## Verification

- All 56 required PostgreSQL tests passed with warnings treated as errors. The suite exercised exact cutoff equality, clock reversal, suffix append and tampering, tenant isolation, rate sharing, role and session guards, all eight direct dependencies, and the oldest format 1 recovery proof.
- All 374 client tests passed. The production build and generation parity check covered 114 browser operations. Ruff lint and format, strict mypy, web lint and Prettier passed. The nested pnpm launcher emitted its existing engine warning. Runtime checks confirmed Node 24.22.2 through Volta and pnpm.
- In the isolated connected browser suite, both new Audit cases passed on desktop and mobile. The no-prefix result came from the live API. The linked, invalid and incomplete UI states used contract-validated response fixtures and were separately verified on the real PostgreSQL API. The cases checked explicit submission, strict local evidence, viewer/analyst refusal, no retries, late sign-out and Axe and viewport fit. The first run completed 22 cases and timed out on sign-in for an existing desktop case and screenshot capture for an existing mobile case. A fresh isolated targeted run passed all four cases for those two flows across both viewports. All 24 unique cases were observed passing across the two runs. Both labs reported cleanup.

- The scanner found zero findings in the 21 authored files. The expanded scan stalled on the generated validator batch and was stopped. Generated OpenAPI and browser artifacts passed independent regeneration parity. Track scanner runtime under MG-005.

## Next MG-066 increment

Bind a versioned administrator seal to the exact reviewed prefix and linked identities using additive storage. Derive counts and the dependency fingerprint from the same verified membership, and check the original anchor again during direct and portable recovery. Qualify physical retention separately. Rehearse the protected schema 0043 candidate on an owned encrypted restore. Continue managed backup recovery under MG-067/103. Shared promotion requires separate authorization for the exact candidate.
