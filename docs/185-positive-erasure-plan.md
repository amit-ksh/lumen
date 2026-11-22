# Checkpoint 185 - Verify the positive-evidence erasure plan

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [Testing guide](e2e-testing-guide.md)

The internal administrator review starts from the recorded positive-evidence expiry. It verifies the tenant audit chain, the approval's exact closed group and source membership, and the original retired evidence. It uses the same retained-row digest as portable format 9. Its new digest binds the approval audit hash, the retained-row digest, and the table name, row count and ordered cryptographic commitment of every deletion phase. The phase commitments support proving a removed prefix and retained suffix without preserving removed row contents.

The removal order starts with approved alert matches and then failure-window witnesses and snapshots. The nine existing source-removal phases follow. Their queries use exact source membership or the tenant-scoped event parent. The shared chunk primitive selects at most 500 primary keys and applies the same tenant condition to selection and deletion. Closed group identities, approval, replay fences, source completions and audit remain addressable. This schema 0035 change exposes an internal read-only plan. Durable authorization, the worker lifecycle and recovery of partial and completed deletion follow.

## Verification

- The first focused case reproduced the missing planner. The rehearsal then confirmed that the installed PostgreSQL RESTRICT constraints refuse event-first deletion with SQLSTATE 23001. The test checks the inner evidence predicate inside the rehearsal transaction and uses an actual read-only repeatable-read snapshot for the portable restore check.
- All four new PostgreSQL cases passed in 35.86 seconds. They check the installed tenant foreign keys for all 12 phases, tenant and role refusals, timezone-stable commitments, a same-count change to an exact row, and refusal of a missing witness. The owned savepoint rehearsal removes the planned rows in order, preserves the approval receipt and the six successor events, and verifies that the current evidence verifier refuses unjournaled removal. Rollback restores the original plan and portable format 9 verification.
- All 38 existing approval, grouping, direct and portable recovery, bounded source purge, rollback and real browser-wire cases passed in 185.99 seconds.
- Python lint and formatting, strict typing of 181 sources, OpenAPI and all 99 generated browser operations, and the pinned dashboard production build passed. Both offline API packages matched the four changed runtime files and contained no private paths.
- The staged secret scan found zero findings across 14 paths. All 23 added local documentation links resolved.
- The shared demo dashboard and API readiness returned HTTP 200 on the approved schema 0030 deployment.

## Next checkpoint

Continue MG-066 with a durable exact execution decision, a journal that commits each bounded removal with its progress proof, and direct and portable recovery that distinguishes retained, partially removed and completed evidence. Rehearse crash and retry behavior and verify absence without losing holds, audit, receipts, or source fences before exposing cleanup. The current PostgreSQL rehearsal removes rows only inside an owned rolled-back savepoint.
