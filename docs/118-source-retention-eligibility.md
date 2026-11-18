# Checkpoint 118 - Completed source retention eligibility

MG-066, NFR-011, FR-006/007/014/018/019 and NFR-003/004/006/012.
Base `7f9165f` on `codex/mg066-retention`. Read the accepted source and retention
decisions and the full implementation plan. [ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md),
[ADR-0045](adr/ADR-0045-source-retention-state.md), [MG-066-D1](mg066-retention-plan.md)

Eligibility identifies a tenant-owned source and uses the latest tenant policy.
An absent or disabled period blocks new expiry. An existing run takes
precedence over later policy changes. Completion must bind the current source
and finalized watermark. Recompute the original completion digest over the
bounded stable key/hash pairs and confirm the declared record count and time
extrema. The completion endpoint uses the same digest encoding.

Require one dispatched job per event and one for completion. Require an exact
set of completed event tasks for all three reviewed network rules and a
completed finalizer. Resolve rule version and specification through the same
validator the worker uses. Require event evaluations, window admissions and
finalized negative anchors. Pending, leased, failed or missing work blocks
expiry even when the source window has finalized.

A matched evaluation, alert match, positive anchor, snapshot or witness pins
the source. This includes a matched evaluation without an alert link and
evidence linked to resolved or manual investigations. Tenant and source scope
keep unrelated evidence from blocking eligibility.

Age uses the maximum relevant server clock, including completion, finalization,
latest durably received batch, and terminal work. A new duplicate batch starts
the age again. Reject a naive or regressed clock, future work, missing batch
history and deadline overflow. Normalize to UTC and compare at the exact
configured-day boundary. The read result contains the policy version, reason,
and applicable completion and deadline. The eventual producer must recompute
under the required transaction and lock order.

Migration `0022_retention_source_indexes` adds five tenant/source indexes
for batches by receipt time, receipt results, jobs, snapshots and witnesses.
The migration supports index-only rollback while preserving existing runs
and source data. Use the indexed paths and existing fixture record cap to
bound the eligibility read. Index creation takes a bounded lock wait. The
developer environment remains on its accepted migration pending integration.

The first PostgreSQL selection passes 47 cases in 126.65 seconds. Added evidence
and edge cases pass 14 cases in 79.60 seconds. The first wider test session lost
its handle without a terminal report and no matching process remained on the
host. The replacement run uses separate artifacts.

The resumed regression passes 198 cases in 758.01 seconds
with zero failures or skips. It covers current source eligibility, durable storage,
the five machine expiry guards (including actual Forwarder TCP/CLI), historical
schema migration, original completion and the generated contracts. The reviewed
1,000-event source passes with exactly 1,001 dispatch jobs, 3,001 tasks,
3,000 event evaluations and 1,000 admissions. Its eligibility read takes
1.198 seconds on this run. This timing is from one local fixture.
Native JSON, log and XML are under artifacts/checkpoint118-native-resumed.*.
The seven checked source and test hashes match the run inputs.

Lint, format (295 files), and strict typing (161 sources) pass. The offline API
wheel and source archive build and contain the exact eligibility and migration
files. The developer checkout passes all 13 readiness checks and preserves all
three container identities, its private configuration and stash. The production
capacity profile, browser suite and release gates still require qualification.

The generated OpenAPI and browser contract checks use the existing generators.
There are no public API or web changes in this checkpoint. The implementation
ledger records the state of the developer environment.

Continue MG-066 with event, monitoring, export, investigation and worker expiry
consumers, transactionally audited run creation and bounded purge, checked
explicit retry, and the authorized Settings UI. Eligibility performs only reads
and the cleanup feature remains disabled. Later retention entities and all
external enablement and release gates stay in the roadmap.
