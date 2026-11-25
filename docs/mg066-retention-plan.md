# MG-066-D1: Retention, replay expiry and evidence lifecycle

[Checkpoint216](216-audit-epoch-seal-dashboard.md) connects explicit administrator seal confirmation and verified receipt recovery. Continue protected release qualification and independently qualified audit lifecycle changes.

[Checkpoint215](215-audit-epoch-seal.md) adds the test-profile seal and format 16 proof. Connect administrator confirmation and receipt readback and qualify physical retention and deployment separately.

[Checkpoint214](214-audit-epoch-preview.md) adds the contiguous cutoff and original-chain verification in Audit history. The result shows direct recovery dependencies and conservative legacy events. Next is an exact, additive seal and its recovery evidence.

[Checkpoint213](213-device-removal-dashboard.md) verifies the test-mode device removal approval, confirmation and receipt workflow. The audit lifecycle starts with a contiguous audited prefix, explicit dependency pins and original receipt compatibility. Epoch seals and compaction require separate exact recovery proof.

[Checkpoint212](212-device-erasure-and-recovery.md) adds current-scope test-mode device removal and recoverable receipts. The dashboard confirmation follows. Completed source projections and existing replay proofs stay intact.

[Checkpoint211](211-retained-device-storage.md) adds durable erased-device storage and closed retained-header reads. Freeze the intact device v1 projection and preserve the archive clock for replay and historical joins. Exact removal and receipt recovery remain required.

[Checkpoint210](210-identity-erasure-preview.md) defines the bounded preview for five archived-device fields and for preservation of the complete finalized source row. Implement typed erased headers, exact execution authority and verified recovery as the next steps.

[Checkpoint209](209-identity-retention-approval-dashboard.md) connects exact device and source identity consent and receipt discovery. Continue with the bounded removal preview. Change a stored identity only under separate verified authority, with the historical UUID, replay fence and existing positive-evidence proof preserved.

[Checkpoint207](207-identity-retention-consent.md) adds exact administrator consent for an archived device or a replay-fenced source with verified completed cleanup. [Checkpoint208](208-identity-approval-recovery.md) verifies both consent types through direct and portable format 14 recovery and two encrypted PostgreSQL archives. The dashboard and a separate bounded removal operation remain to be verified.

Status: completed-source retention is available in the local developer app.
Policy is unconfigured. Older-backup reconciliation and later classes remain open.
Date: 2026-11-18. Source baseline bc6c094. Priority P1.
Requirements: NFR-011; FR-006/007/014/018/019; NFR-003/004/006/009/012.
Dependencies: existing source completion, deterministic worker finalization,
authorization, audit and human workflow. Full image/release gates remain open.
Read [privacy](11-privacy-data-classification.md), [retained roadmap](28-implementation-roadmap.md)
and [ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md),
[ADR-0035](adr/ADR-0035-workspace-label-settings-and-boundaries.md) and
[ADR-0036](adr/ADR-0036-independent-worker-head-locks.md).

## User outcome and retained scope

Administrators can configure entity-specific retention, inspect eligibility and
blocked reasons, explicitly authorize deletion, and verify durable results.
Existing evidence, human history, replay identity and tenant isolation must stay
correct. No universal legal period or implicit enablement is assumed. Never
apply cleanup to the shared developer data merely to demonstrate the feature.
Tests own their random mediguard_test schemas and synthetic records.

The full MG-066 commitment includes source metadata, derived evidence and closed
investigations, immutable configuration dependencies, authentication/contact
records, audit lifecycle, and backup/external-copy limitations. The first delivery
below implements completed sources without evidence references. It does not
complete MG-066 or remove later entity classes. Keep unsupported classes visibly
unconfigured; configuring one class must not imply all retention is configured.

## Observed implementation and three design reviews

Read all model imports used by Alembic, source registration/completion/ingestion,
worker leases/finalization/head locking, human history, audit encoding, exports,
workspace contracts, forwarder transport and their callers. Current registered
metadata has 51 tables and 131 FK constraints, all inventoried from the actual
SQLAlchemy definitions in ignored checkpoint115-retention-model-graph.json.
These are executor reviews, not independent assurance.
There are 20 committed migrations. This is source inspection, not proof that a
new purge transaction or every current DB constraint has been exercised.

1. Event-age DELETE is rejected. Ingest results, evaluation jobs/tasks,
   admissions, identity candidates, evaluations and NET-003 anchors/witnesses
   restrict event deletion. Positive snapshots and human history retain further
   references. Synthetic observed time is not a retention clock.
2. Deleting a completed source graph is insufficient. Source registration is
   idempotent and can recreate a removed source; old batch receipts and event
   identity must have an explicit expiry boundary. Completion alone also does
   not mean all rule work is finished. Unbounded duplicate batches make one large
   source transaction unsafe even though each fixture has at most 10,000 events.
3. Adopt a durable source-expiry fence, finalized/terminal-work checks, explicit
   evidence pins, bounded resumable leaf deletion and minimized audit. Retain the
   source/completion identity and a content-free run record. Use existing house
   auth/transactions/lease patterns; no broker, generic workflow engine, arbitrary
   table selector or second authorization system.

## Entity lifecycle matrix

| Class | Required expiry basis and protection | Delivery |
|---|---|---|
| Completed source metadata and negative derived work | Server finalization/completion/latest batch receive/terminal work clock; explicit policy; every evidence reference pins | First implementation below |
| Positive events, snapshots and witnesses | Preserve while any alert/incident/history/hold depends on them, including resolved incidents | Format 8 and direct recovery bind exact retained NET-003 window evidence for retired cases in [Checkpoint175](175-retired-window-evidence-recovery.md). The bounded administrator dependency review is available on the branch in [Checkpoint176](176-positive-evidence-dependency-review.md). A separately approved default-disabled period is available on the schema 0033 branch in [Checkpoint177](177-positive-evidence-retention-period.md). The exact timing and approval review binding are implemented in [Checkpoint178](178-positive-evidence-retention-timing.md) and [Checkpoint179](179-positive-evidence-review-binding.md). [Checkpoint180](180-positive-evidence-expiry-storage.md) adds durable approval storage. [Checkpoint181](181-positive-expiry-network-grouping.md) adds separate successor grouping after a verified closure. [Checkpoint182](182-positive-expiry-approval-and-fences.md) adds atomic approval and source fences. [Checkpoint183](183-positive-expiry-recovery.md) covers approved positive scope, still-retained evidence and source fences in direct and portable recovery. [Checkpoint184](184-positive-expiry-settings.md) adds the guarded operator routes and Settings with durable receipt recovery. [Checkpoint185](185-positive-erasure-plan.md) verifies the exact read-only plan and its bounded leaf order in PostgreSQL. [Checkpoint186](186-positive-erasure-authorization.md) records the separate erasure authorization and exact format 10 recovery while the evidence is retained. [Checkpoint187](187-positive-erasure-chunks.md) adds resumable bounded deletion with an audited prefix journal. [Checkpoint188](188-positive-erasure-recovery.md) verifies direct and portable recovery of the exact partial and completed progress and restores three encrypted archives. [Checkpoint189](189-positive-erasure-worker.md) connects the authorized operation to bounded worker dispatch and restart. [Checkpoint190](190-positive-erasure-settings.md) adds administrator plan review, exact consent and durable progress. [Checkpoint191](191-combined-retention-upgrade-rehearsal.md) verifies the combined upgrade, guarded rollback and resume from an encrypted restore. Protected promotion remains required. |
| Closed investigations, notes and operation receipts | Independent hold on the typed investigation, with a verified human closure and an age basis no earlier than the latest case update or hold release. Preserve original audit and history while defining expiry. | [Checkpoint150](150-investigation-retention-holds.md) verifies the isolated hold API and clock. [Checkpoint151](151-investigation-hold-recovery.md) verifies direct and portable version 6 recovery. [Checkpoint152](152-investigation-hold-ui.md) verifies administrator review. [Checkpoint153](153-schema0027-cutover-rehearsal.md) verifies the protected cutover rehearsal. [Checkpoint154](154-investigation-hold-local-promotion.md) verifies local promotion. [Checkpoint155](155-investigation-expiry-review.md) adds the separate period, timing and observed graph. [Checkpoint156](156-investigation-retirement-boundary.md) enforces typed retirement across active reads and stale writes while preserving detector-facing provenance. [Checkpoint157](157-investigation-content-erasure.md) implements the isolated audited content removal transaction. [Checkpoint158](158-investigation-retirement-recovery.md) verifies exact retirement recovery. [Checkpoint159](159-investigation-retirement-api.md) verifies public approval and durable receipt lookup. [Checkpoint160](160-investigation-retirement-dashboard.md) adds the administrator policy, reviewed case approval and durable receipt lookup in the branch lab. [Checkpoint161](161-investigation-retirement-upgrade-rehearsal.md) verifies the protected upgrade and physical restoration after retirement. [Checkpoint164](164-investigation-retirement-local-promotion.md) promotes schema 0030 and verifies readiness with the investigation policy disabled. Later record-class lifecycles remain required. |
| Baselines/mappings/inventory/source identity | Keep versions referenced by retained evidence and replay fences; retire only through an explicit identity lifecycle | [Checkpoint192](192-configuration-retention-review.md) adds administrator baseline and mapping dependency review across original event binding, bounded candidate evidence and source-time selection. [Checkpoint193](193-configuration-retention-timing.md) implements the separate configuration period and UTC timing with the displayed pins intact. [Checkpoint194](194-configuration-retention-review-binding.md) binds a dependency-free timing review to the owned publication, policy and full reviewed catalogue. [Checkpoint195](195-configuration-retention-approval.md) records durable scoped approval and receipt readback on schema 0039. [Checkpoint196](196-configuration-approval-recovery.md) verifies retained approvals in direct recovery and portable format 12. [Checkpoint197](197-configuration-retention-dashboard.md) verifies dashboard confirmation and receipt recovery. [Checkpoint198](198-configuration-erasure-plan.md) verifies the read-only removal preview and sets the minimal retained header and source fence design. [Checkpoint199](199-configuration-erasure-storage.md) verifies erased-state storage and the source admission guard on schema 0040. [Checkpoint200](200-configuration-erasure-transaction.md) verifies the atomic erasure transaction and exact receipt readback in the isolated test environment. [Checkpoint201](201-configuration-erasure-recovery.md) verifies erased-state recovery in direct and portable format 13 and two encrypted restores. [Checkpoint202](202-configuration-erasure-dashboard.md) verifies the connected removal and receipt workflow with retained headers. [Checkpoint204](204-identity-retention-review.md) verifies the device and source dependency review. [Checkpoint205](205-identity-retention-periods.md) verifies separate periods, authoritative timing and protected rollback. [Checkpoint206](206-identity-retention-review-binding.md) verifies exact bounded review commitments. Protected rollout and exact consent, preservation and recovery remain required. |
| Sessions, revoked credentials, heartbeats and rate buckets | Server expiry/contact clocks plus live-authority, SYS gap and historical-credential references | [Browser session API](129-browser-session-retention.md), [Settings](130-browser-session-retention-settings.md) and [receipt recovery](131-browser-session-receipt-recovery.md) verified. [Shared developer promotion](133-browser-session-retention-local-promotion.md) leaves the policy disabled. [Revoked sensor proof retention](134-revoked-sensor-proof-retention.md) is available on the isolated branch with [credential recovery coverage](135-revoked-sensor-proof-recovery.md). [Credential Settings](136-revoked-sensor-proof-settings.md) adds eligibility, explicit approval and receipt lookup. [Shared developer promotion](138-revoked-sensor-proof-local-promotion.md) verifies the disabled default. [Rate-bucket reclamation](139-auth-rate-bucket-retention.md) adds bounded idle cleanup in the worker. [Heartbeat diagnostic retention](140-heartbeat-diagnostic-retention.md) adds the isolated approvals and API. [Heartbeat recovery](141-heartbeat-diagnostic-recovery.md) checks the exact approval and erased markers. [Heartbeat Settings](142-heartbeat-diagnostic-settings.md) adds the reviewed approval and receipt workflow. [Shared developer promotion](144-heartbeat-diagnostic-local-promotion.md) verifies the disabled default. Other record classes remain required. |
| Saved predicates | Owner-only period based on the last saved change. Current role limits eligible resources. Existing explicit owned deletion remains available. | [Checkpoint145](145-saved-filter-retention.md) verifies the isolated API, bounded approval and minimal markers. [Checkpoint146](146-saved-filter-recovery.md) verifies exact recovery. [Checkpoint147](147-saved-filter-retention-ui.md) adds the owner workflow. [Checkpoint148](148-schema0026-cutover-rehearsal.md) verifies the protected clone and guarded cutover. [Checkpoint149](149-saved-filter-retention-local-promotion.md) verifies coordinated promotion with the period disabled. |
| Audit chain and linked history | Current verifier starts at genesis; no prefix deletion until explicit epoch/checkpoint proof and dependent history handling exist | Later coherent audit lifecycle; external anchoring remains MG-088 |
| Encrypted backups and retained artifacts | Separate approved recovery/retention policy, key lifecycle and restore reconciliation | MG-067/102/103, not erased by deleting DB rows |
| CSV, SIEM and other copies | Report precise application deletion scope; independent copy policies and authority apply | MG-082/084/102/103; no remote delete/control added |

## First implementation contract

Add typed retention-policy revisions and source-retention runs, with composite
tenant references to actor, source and policy. Default is absent/version0/disabled.
An administrator chooses completed_source_days explicitly (integer 1..3650 or
null to disable), with a bounded rationale and expected policy version. No period
is asserted to be legally sufficient. Immutable revisions serialize under the
existing tenant writer head; a no-op does not invent a new approval. No secret,
provider, capture or arbitrary runtime setting is editable here.

Proposed API: admin GET/PATCH /api/v1/retention-policy; bounded admin GET
/api/v1/retention-candidates; admin POST /api/v1/retention-runs; admin GET
/api/v1/retention-runs/{id}. Also provide explicit admin POST /api/v1/retention-runs/{id}/retry with expected
run revision, so exhausted or corrected failures can resume under fresh review.
Freeze the exact typed contracts before generation.
Reuse current session/Origin/CSRF, admin rate/read budgets, tenant predicates,
error envelopes and expected-version/unknown-outcome behavior. Reject every
unknown query/body field, caller clock, tenant, table, WHERE clause or raw SQL.

A run request contains only operation UUID, current policy version and one owned
source UUID. Its tenant-scoped ID can equal the operation UUID so a lost response
can be reconciled by GET without retrying deletion. Same intent returns the same
run; changed source/policy conflicts. Every later operator access needs current
admin authority. No browser token is persisted for background execution.

The approved policy is a tenant resource, not a delegated login session. A
bounded system worker may apply the recorded policy; disabling it prevents new
expiry fences. A committed fence and already-authorized purge remain irreversible
and finish under their original revision. UI must explain this before approval;
disabling or lengthening retention cannot resurrect removed data. Do not add a
purge-on-startup, automatic developer DB migration, or default cleanup schedule.

### Eligibility and clocks

Require all of the following in a fresh, tenant-scoped transaction:

- A real SourceCompletion, matching SourceWindowClock completion and non-null
  finalized_at. All original event dispatch jobs are dispatched and every rule
  task is done, including source finalization. Validate exact declared event
  count, one matching dispatch job per event/completion and expected typed
  rule/version/spec task coverage before fencing. Empty or partially missing
  sets cannot pass by vacuous all-done checks. Pending, leased, failed, missing
  supported coverage or inconsistent facts block expiry; silence is not success.
- Retention age uses the maximum server completion, finalization, latest
  accepted batch receive and terminal source-job/task finish time, not the
  fixture's historical observed interval. Newly completed derived work must not
  disappear immediately because the source completed much earlier.
  No future/regressed/naive clock or equality-boundary ambiguity. State explicitly
  that eligibility begins at age >= configured duration and test microseconds.
- No matched RuleEvaluation, AlertMatch, FailureWindowSnapshot or
  FailureWindowWitness depends on any source event/evaluation/anchor. Pin both
  anchor and witness roles. A resolved incident does not release these pins.
  Do not change severity, close incidents or erase source evidence to qualify.
- No existing run except reconciliation of the same intent. All joined source,
  sensor, completion, clock and task facts agree in tenant and ownership. Wrong
  tenant and missing identifiers produce the same unavailable response.

Preview is informational. POST recomputes eligibility with current authority and
policy, and creates the unique run/fence plus retention.started audit atomically.
Failed authorization, budget, clock, guard, intent or commit yields zero deletes.
Retain SourceSession, SourceCompletion and SourceWindowClock as replay/closure
identity; the run contains no IPs, packet content, note or raw request body.

### Replay and every read consumer

A committed source-retention run is the source-expiry fence, even if cleanup is
pending or failed. Current sensor authorization and exact ownership precede this
check. Registration of the same replay identity, source GET, completion GET/POST
and ingestion return a fixed source_expired HTTP410 without revealing old body,
receipt or credentials. Never mint a new simulation_run_id automatically.
Existing forwarder transport already halts unknown non-200 statuses; add explicit
410 coverage proving no ACK, quarantine or checkpoint advance and no retry loop.

This is a deliberate amendment to ADR-0022's original receipt-retry lifetime,
required by configurable deletion. Record that lifetime and the new error in the
implementation ADR, API contract and operator UI. Before expiry, unchanged batch
and event retries still return exact original receipts. After expiry they fail
closed rather than recreating records or claiming a deleted row was just stored.
FR-006's no-duplicate event/alert invariant is retained. Explicit new simulation
runs remain separate authorized identities; previous expiry is not an implicit
new-run request.

Hide fenced sources before returning metadata while physical cleanup is pending.
Actual consumer scope: sources.service/completion, ingestion.service,
events.service, monitoring.dashboard/peers, exports.service,
investigations.service, detection.clock/windows/worker, and any future canonical
projection. Current positive evidence must make the source ineligible, so a fence
there is an integrity failure, not permission to return incomplete evidence.
Audit historical references remain accurately historical. Browser caches must
invalidate after a confirmed run and reconcile uncertain outcomes explicitly.
Other browser memory and already downloaded copies cannot be erased by a server
DELETE; do not claim client-copy erasure. A fresh expired response must clear
stale rendered selection instead of presenting it as current server evidence.

### Bounded deletion, concurrency and verification

Use the current head-before-resource ordering, tenant writer mode, sensor/source
locks and transaction deadlines. Do not take an incompatible table lock or
upgrade a SHARE head. Independent negative completions use KEY SHARE, compatible
with writer head mode; the head alone does not prove every queue is idle. Lock
and verify terminal source jobs/tasks under their actual claim/lease protocol.
Claim races, delayed workers and invalid positive hints need real PostgreSQL
barriers, not a mocked idle assertion. No new reprocessing can enter an expired
source; future reprocessing APIs must keep this guard.

A durable source-run row stores a monotonic revision, phase, safe status, counters and the existing
opaque lease token/deadline/attempt pattern. This is justified by the observed
unbounded number of retry batches. Process at most 500 selected leaf rows per
transaction, one reviewed phase at a time; index every tenant/source/phase scan.
Use explicit typed target queries, parameterized SQL and deterministic PK order.
Never apply DELETE CASCADE to the entire tenant/source graph.

The actual current FK graph permits this leaf-first order:

1. failure_window_anchors
2. rule_evaluations
3. rule_tasks
4. ingest_results
5. window_admissions
6. event_identity_candidates
7. evaluation_jobs
8. ingest_batches
9. network_events

External children that must pin instead of being deleted are alert_matches,
failure_window_snapshots and failure_window_witnesses. Recheck graph assumptions
when any model changes; RESTRICT remains the final guard. Any unexpected FK,
missing evidence, lease loss or query failure rolls back its current chunk and
reports a safe failed/retry state. Never call partially purged data fully deleted.
The committed fence remains, and prior chunk counters cannot be applied twice.
Finite retry exhaustion needs explicit admin recovery with current run revision,
current authority and transactional audit; never use a resettable attempt count
or a repeated phase as the optimistic revision. No automatic browser retries.

Deletion, phase/counter advancement and minimized retention progress audit share
the same transaction. Final done requires verified zero residual target rows,
paired start/completion audit and preserved unrelated/pinned graph facts. Counts
are observed DB row counts, not requested limits. Crash before commit removes
nothing; crash after commit resumes from durable state. Keep previous failures.

## Implementation sequence and acceptance

1. Freeze the lifecycle ADR and closed schemas, additive migration/indexes,
   audit action/metadata and source-fence checks. Empty/prior migration upgrade,
   downgrade refusal with retained runs and unchanged old data are mandatory.
2. Deliver admin policy, bounded eligibility and explicit run/status endpoints,
   all source/read guards, worker chunking and forwarder410 behavior together.
   No deployed setting is enabled before the consumer and worker exist.
3. Generate the browser contract; implement light Hugeicons Settings UI for
   scope, preview, explicit approval, current version, pins and partial/failure
   reconciliation. Keep all other classes visibly pending. No auto retry.
4. Run full affected native/API, real browser/mobile/Axe, packages/build, static,
   secret/dependency gates, replay/worker regressions and zero-source-override
   controls. Verify shared developer data/settings unchanged. Commit the completed
   increment, then continue every later row of the lifecycle matrix.

Required failure tests: all real role/session/Origin/CSRF and two-tenant/foreign-
parent negatives; disabled/stale policy; epoch clock and exact boundary; incomplete
source/unfinished, failed or missing jobs/tasks; matched unlinked evaluation; anchor-only and
witness-only pins; resolved/manual incident pins; concurrent worker/registration/
completion/retry and same-run races; failed intent/commit; each chunk crash and
final commit loss; stale lease; unexpected new FK; bounded large retry history;
all read/export surfaces during partial cleanup; exact pre-expiry ACK and halted
post-expiry replay without resurrection; row/audit verification; unknown browser
outcome, keyboard/mobile, denied/stale/pinned/failure states and no content leaks.

## Operational and remaining gates

The developer deployment runs schema0022 with retention unconfigured.
Actual developer purge requires a deliberate configured policy and an explicit
operator action with reviewed impact, and any destructive operation outside the
authorized synthetic test scope needs its existing approval. No real traffic,
payload, new external disclosure, provider request or device/clinical action.
Do not describe SQL deletion as physical-media secure erasure or deletion of
backups/downloads/receiver copies. Image advisories, independent review, managed
recovery and the complete retained feature ledger stay open.

This plan resolves the first source lifecycle and identifies later entity design
work; it is not complete retention/release acceptance. No migration/ADR number is
reserved here. Next MG-066 increment must implement the first vertical slice and
its consumers, not expose a nonfunctional cleanup switch or claim the whole
requirement from a source-only test.

Implementation update: [checkpoint117](117-source-expiry-machine-guards.md)
qualifies the five machine expiry guards and Forwarder halt on the isolated
branch, after checkpoint116 storage. This preserves every remaining consumer,
eligibility, bounded cleanup/audit, checked retry and full API/UI requirement.
The original main native baseline is now1946 pass; branch acceptance remains
separate. No source is expired in the developer application and no cleanup
producer or setting is enabled.

Checkpoint118 implements the internal eligibility decision and source indexes.
An authorized producer still needs a fresh transaction, serialized recomputation
and atomic audit and fence creation. Read and worker fencing, bounded cleanup,
explicit recovery and admin API/UI acceptance remain required.
[Checkpoint118](118-source-retention-eligibility.md)

Checkpoint119 guards live event reads, observed aggregates, event export,
investigation evidence, snapshots and derived bundles, and worker claims and
lease validation. The authorized producer must still serialize eligibility,
commit a fence and audit together, and provide bounded purge and checked
recovery before rollout. [Checkpoint119](119-source-expiry-read-and-worker-guards.md)

Checkpoint120 adds the internal policy revision and run approval transaction.
It proves bounded work locking, same-intent reconciliation and atomic audit
and fence insertion. Bounded purge and explicit recovery are next, followed
by the admin routes and settings.
[Checkpoint120](120-transactional-retention-approval.md)

Checkpoint121 adds the internal lease-checked purge and explicit administrator
retry. It records exact chunk counts and preserves replay parents and evidence.
Worker scheduling, public routes, settings and coordinated rollout remain next.
[Checkpoint121](121-bounded-retention-purge.md)

Checkpoint122 adds tenant-scoped administrator policy and run routes with a
bounded candidate page and detailed selected-source eligibility. The existing
worker shares its action budget across the four detection queues and retention.
The settings UI and affected desktop/mobile/accessibility acceptance are next.
The developer runtime keeps the accepted schema and data. All later lifecycle
classes remain required. [Checkpoint122](122-retention-admin-api-and-scheduling.md)

Checkpoint123 implements administrator Settings using the generated contracts,
review dialogs, separate policy and run approvals, source eligibility reasons,
and exact run reads after uncertain outcomes. Desktop and mobile acceptance
includes real source expiry and version-checked retry in the disposable lab.
The developer deployment still uses its accepted schema. The deployment
rehearsal and every later lifecycle class are next. [Checkpoint123](123-retention-settings.md)

Checkpoint124 verifies rollout readiness at the schema boundary, guarded
rollback, exact restored rows and an active run that finishes with the
original replay fence. An archive captured before approval still needs
reconciliation before access or replay after restore.
[Checkpoint124](124-source-retention-deployment-rehearsal.md)

Checkpoint125 promotes the rehearsed source, API, worker and Settings to
the local developer application. The cutover preserves the existing synthetic
records and leaves source retention disabled. [Checkpoint125](125-source-retention-local-promotion.md)

Checkpoint126 adds the offline, read-only comparison of a trusted current
database to a candidate restore. A missing expiry fence blocks the recovery
check even when the candidate audit chain verifies. The test uses actual
pre- and post-approval PostgreSQL archives. Independently retained continuity
evidence and recovery when no current trusted reference survives remain
required. [Checkpoint126](126-retention-recovery-coverage.md)

Checkpoint127 retains a compact, privately stored witness for the current
fence and audit sequence. Verification uses the fingerprint from independent
trusted custody and can proceed without connecting to the original reference.
Approved fences outside the capture and reconstruction of a missing fence
remain requirements. [Checkpoint127](127-retention-recovery-record.md)

Checkpoint128 recovers an approval accepted after the physical base backup
by replaying WAL from a separate archive to a named target. The original
database is unavailable during validation. The restored worker finishes the
same fenced run and exact replay remains expired. Managed archive continuity
and later classes remain required. [Checkpoint128](128-retention-wal-recovery.md)
