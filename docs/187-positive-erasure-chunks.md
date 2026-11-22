# Checkpoint 187 - Journal bounded positive-evidence erasure

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [Checkpoint186](186-positive-erasure-authorization.md)

The internal PostgreSQL executor acquires the tenant writer and verifies the authorization, audit chain and current step. The first chunk seals the retained source, completion and closed grouping rows and each retired case's original detector and history binding. Later chunks verify that seal and the preceding journal. Each chunk streams the current phase's surviving rows in primary-key order to reconstruct the authorized hash from the recorded prefix. It deletes at most 500 selected keys and verifies the exact returned rows before recording the next prefix, count and system audit in the same transaction. A stale step fails before another chunk is deleted. Failed audit writes roll back both the rows and the journal.

Schema 0037 protects the journal with tenant-owned authorization and audit foreign keys, and refuses downgrade after recorded progress. Receipt and replay-fence facts from the original positive expiry remain addressable. Execution currently runs through the internal executor in disposable tests. The current restore path refuses partial and completed progress. A record captured before a chunk also rejects a later audit head.

## Verification

- All 99 real browser operations validate against the generated contract. The audit projection carries the system actor, operation reference and minimized progress digest. Fresh migration and model parity and prior-schema upgrade passed.
- All 360 client cases passed. Strict typing of 182 Python sources, lint and formatting, generated contract checks and the dashboard production build passed. Both API distributions matched the ten runtime files. The source archive includes the exact journal migration.
- The shared developer demo remained on the approved revision 73d00b4. Its dashboard and API readiness both returned HTTP 200.

- The disposable run completed all 12 phases, including 500-row splits in ingestion results and batch receipts. It rejected changes to a surviving row with the same count, a tampered prefix, another tenant's operation and a stale step. Audit failure rolled back both the deletion and the newly appended audit record. The successor source retained six events. Ingestion replay and completion of the original source still returned HTTP 410.
- A concurrent rehearsal exposed PostgreSQL's actual lock deadline. The executor translates the rolled-back contention to a retryable conflict. The final nine authorization and progress cases passed in 85.65 seconds, including a deterministic held-lock refusal and a fresh losing authorization after commit. The broader run passed 52 cases. Its one authorization lock-timing failure is covered by the corrected and passing focused run.
- Both desktop and mobile audit workspace cases passed and their disposable schema was removed. The staged and final changed-path secret scans found zero findings across 28 distinct paths and verified all 23 local links.

## Next checkpoint

Verify every journal step and its surviving rows in direct and portable restore, including committed partial and completed lab archives and rollback refusal. Add exact receipt readback across each stage before connecting the retained worker lifecycle, API and Settings under MG-066.
