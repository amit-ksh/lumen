# Checkpoint 121 - Bounded source retention purge

MG-066 and NFR-011. Base `d5f1d3b` on `codex/mg066-retention`.
[Retention plan](mg066-retention-plan.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

The retention worker claims a tenant-owned approved run with an opaque lease
token, a deadline and a monotonic run version. A transaction checks all three
before progress. It verifies the original approval audit and checks for
positive evidence and nonterminal source work before deleting any rows.
The tenant writer head is acquired before the run row.

Each transaction selects and locks up to 500 source-owned primary keys in one
of nine fixed phases. Keys come from PostgreSQL in primary-key order. Where a
table lacks a direct source key, the query joins through tenant-owned events.
Rows returned by DELETE determine the count. Counters, phase, status and an
audit entry commit together. Finalization checks all target phases for residual
rows before switching to done. The stable source identity, completion,
window clock, run and original policy approvals remain available for replay
protection and reconciliation.

A worker response lost after commit is reconciled against the stored run.
An old lease cannot repeat deletion. A failure rolls back its current chunk.
A database error schedules bounded backoff and eventually an explicit failure.
Unexpected positive evidence, a missing approval audit or structural
inconsistency pauses immediately for review. A current tenant administrator can
retry a failed run using the exact canonical version string. Retry clears the
attempt budget and preserves completed work and the existing fence. A later
policy disable leaves the already approved run authorized. Existing audit
reads can distinguish progress, completion, retry scheduling, failure and
explicit retry.

The first focus run had five failures and seven passes. Four cases hit a
PostgreSQL phase constraint when the final residual query autoflushed a leased
phase 9. The direct final-step reproduction verified that exact constraint.
The state transition now follows successful residual and lease validation.
The fifth failure involved a test-only fence that was not yet due. With the
fixture clock advanced, it verifies that an unaudited run cannot delete.
Preserved evidence uses checkpoint121-first and checkpoint121-final-phase-red.

All 14 corrected focused cases pass. Tests use random owned PostgreSQL schemas,
including real approval, 506-row receipt/batch history, positive evidence,
concurrent and stale leases, rollback on lease expiry, and an unexpected
deferred FK that fails at commit. Ten failed attempts preserve the final
event and prior counts. Recovery uses current admin authority and an expected
run version, then completes on the original fence.

Final regression passes 179 tests in 498.41 seconds with no
failures or skips. It covers purge, retained approval and real commit failure,
storage, machine read/replay fencing, browser read and lock behavior, the audit
API and contract regressions. The native test hashes match the source secret
scan. There are no findings in those nine changed files. Reports are under
artifacts/checkpoint121-* in the retention checkout.

A separate PostgreSQL case fails the audit insert in all nine phases. All
prior rows remain exact, and retrying each with its existing lease succeeds.

Ruff, formatting, strict typing for 163 sources, offline API
packaging, generated contracts, 337 client tests and the pinned Node 24.22.2
production build pass. The API wheel contains the exact changed Python modules.
The developer environment passes all 13 readiness checks and the three
MediGuard containers are healthy. Full browser, capacity and release gates
remain required.

The purge entry point is internal. Worker scheduling, public admin controls,
light settings UI and its end-to-end and accessibility acceptance are still
required before rollout. All later retention classes, broader release and
external approval gates remain open.
