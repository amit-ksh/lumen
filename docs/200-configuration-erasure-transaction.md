# Checkpoint 200 - Atomic configuration erasure and receipt recovery

[MG-066](22-issue-backlog.md) | [FR-008/009/014/018/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Erasure storage](199-configuration-erasure-storage.md)

The administrator erasure endpoint accepts an operation identifier, the exact plan digest and an explicit confirmation. It runs in test environments while erased-state recovery is being qualified. Existing administrator, session, CSRF and request-budget checks apply. Under the tenant writer lock it verifies the original approval and recomputes the approved plan against current configuration, policy, reviewed catalogue and retained dependencies. A source registered between review and confirmation prevents erasure.

The operation removes only the peer and service identifiers in one approved baseline snapshot, with services deleted first. It clears the approved revision's retained content fields while keeping the original publication header and version. The resulting receipt, sanitized header, replay interval and audit commit together. An unexpected leaf or missing header aborts the transaction. Mappings preserve the selection header while clearing the original address, configured confidence and rationale. The sensor admission guard applies as soon as a nonempty interval commits.

Receipt readback verifies the original approval audit and subsequent erasure audit, the exact operation and actor, the original content commitment and the surviving publication header and scope. The verifier also confirms the empty baseline content graph. Exact retries for the same actor and request return the committed receipt. An independent administrator can recover the verified receipt in the same tenant by operation identifier. An interrupted response can be reconciled through that lookup.

## Verification

- The original connected test found the missing POST. A first implementation produced a warning-strict failure due to SQLAlchemy's deprecated row tuple method. Direct typed row unpacking corrected it. The final PostgreSQL run passed 36 relevant cases in 197.85 seconds. The cases prove baseline service-before-peer cleanup, mapping scrubbing, continued successor reads, administrator and tenant boundaries, CSRF and explicit consent, competing requests, a rejected commit, tamper refusal and source admission in both serial orders.
- A separate real API test interrupted the response after successful commit. The fresh receipt lookup recovered the original operation and verified that exactly one erasure audit remained. It passed in 6.64 seconds.
- The live wire case covered all 107 browser operations and passed in 26.76 seconds. All 364 typed client tests and pinned formatting, lint and production build passed. Python lint and formatting passed across 385 files and strict mypy passed across 188 sources. Both offline API distributions contain the exact three changed runtime modules.

## Next MG-066 increment

Extend direct and portable verification to cover erased configuration receipt and audit commitments while preserving exact pre-erasure format 12 recovery. Verify physical restoration from an encrypted archive and independent trusted recovery proof. Then add the administrator dashboard workflow and retained history view. This checkpoint uses isolated schema 0040.
