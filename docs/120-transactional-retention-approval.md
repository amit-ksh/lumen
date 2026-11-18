# Checkpoint 120 - Transactional retention approval

MG-066 and NFR-011. Base `cb6b802` on `codex/mg066-retention`.
[Retention plan](mg066-retention-plan.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

An authenticated tenant administrator can approve a new retention policy
revision through the internal service. The expected version detects concurrent
changes. An unchanged period keeps the original revision and rationale.
A null period disables future approvals. Successful changes record a minimized
audit entry in the same transaction. Policy approval timestamps use the
server clock and cannot regress.

Run approval acquires the tenant writer head and locks the owned sensor and
one source. The eligibility transaction locks bounded dispatch and rule rows
in deterministic order and verifies their latest states, specification, clocks,
coverage and positive evidence. A newer duplicate batch receipt restarts the
retention age. Independent workers can use compatible tenant locks, so their
job and task rows are locked and checked before a run can be created.
A lock timeout rolls the transaction back.

The requested operation UUID identifies the tenant-owned run and binds it to
the source and approved policy version. A same-intent retry returns the
existing run, and a conflict is explicit. The stored run takes effect as the
expiry fence only when the transaction also commits its audit entry.
A later policy change does not re-open the source. No event or detection
record is deleted during approval.

The existing audit endpoint can filter or return the new retention records.
The generated audit action and resource enums cover both decisions. The
application is still waiting for the bounded cleanup worker, admin routes and
UI before enabling retention. The developer database uses its accepted schema.

The first native run passes 15 focused cases, including same/different operation
races, unauthorized and foreign sessions, row-lock timeouts, audit failure,
positive evidence, pending work, new duplicate receipts and stale version.
The final run adds checks for the existing filtered audit endpoint and for
all unrelated domain rows to remain exact across approval.

The final scope passes 189 native cases in 719.77 seconds,
including the 1,000-event eligibility fixture, existing audit API and history,
retention storage, machine and browser read integration, and schema contracts.
The PostgreSQL log and result files use artifacts/checkpoint120-native.*. The
seven runtime, generated contract and test hashes match the validated inputs.

One separate PostgreSQL test injects a deferred constraint in its own test
schema. The fence and audit both flush, then PostgreSQL refuses COMMIT and
the prior rows remain exact. Removing the injected constraint permits the
same operation to succeed. The first attempt missed a fixture import. Both
reports are preserved under artifacts/checkpoint120-commit-rollback*.

All 337 client tests pass under pinned Node 24.22.2. Production web build,
Python lint and format, strict types for 162 files, offline packaging and both
contract checks pass. The API wheel contains exact bytes for the three changed
modules. All 13 local readiness checks passed on the main runtime. Full
browser, capacity and release gates remain required.

Next is the bounded worker transaction with progress, lease and retry checks.
Then connect authenticated admin API operations and the settings UI. Later
retention classes and broader release and approval requirements remain open.
