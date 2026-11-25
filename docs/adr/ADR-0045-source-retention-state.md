# ADR-0045: Source retention state and disabled rollout

[Checkpoint212](../212-device-erasure-and-recovery.md) binds the separate device removal transaction to the current approval and preview, exact retained header and audit digest. Portable format 15 binds the erased result for recovery. Execution remains confined to the test runtime pending release qualification.

[Checkpoint211](../211-retained-device-storage.md) adds reciprocal device and receipt constraints, a typed audit entry, and the original device v1 projection. An erased retained header keeps the historical identities and clocks. Format 14 refuses erased device history until it can verify a newer proof.

[Checkpoint210](../210-identity-erasure-preview.md) binds the removal preview to a current verified approval. Device profile content can be separated from the stable identity and original archive clock. Existing source completion and replay proofs retain the complete source row.

[Checkpoint207](../207-identity-retention-consent.md) adds receipt storage and a tenant-locked consent transaction. Device approval keeps direct and ambiguous evidence, including possible candidates omitted by truncation, protected. Source approval keeps the completion clock and replay fence and requires verified terminal cleanup. [Checkpoint208](../208-identity-approval-recovery.md) binds exact typed receipts, audit, original timing policy and the retained graph into recovery coverage. The stable identity roots remain referenced.

- Status: Accepted local source retention implementation. Tenant policy defaults to disabled.
- Date: 2026-11-18
- Issues: MG-066; NFR-011; FR-006/007/014/018/019; NFR-003/004/006/012
- Extends: ADR-0009/0012/0022/0025/0035/0036
- Plan: [MG-066-D1](../mg066-retention-plan.md)

## Decision

Introduce additive immutable RetentionPolicyRevision rows and durable
RetentionRun rows in the isolated implementation branch. Missing policy means
disabled. No migration creates an approval, run, default retention period or
background cleanup. The initial storage checkpoint left retention mutations
and cleanup disabled. See the protocol, approval and scheduling sections below
for the later isolated branch implementations.

Policy revisions bind tenant, version, explicit optional 1..3650-day source
period, bounded readable rationale, approving same-tenant user and server time.
A null period explicitly disables future expiry. The duration is an engineering
input range, not a legal sufficiency claim. The shared RequestContract rejects
caller authority/clocks/scope and hides rejected values; reuse existing rationale
and Unicode-control validators.

A run binds exactly one owned source, its actual same-source completion, an
immutable enabled policy/duration and a same-tenant approver. The non-null period
participates in the policy FK, preventing a disabled approval from authorizing a
run. Unique tenant/source identity prevents a second independent expiry intent;
composite tenant/run identity supports tenant-scoped operation reconciliation.
The stored ready/deadline/fence clocks obey an exact duration in 24-hour units,
independent of daylight-saving calendar days. Real eligibility must additionally
validate server clocks, finalized coverage, terminal work and every evidence pin.
DB storage shape alone does not establish those domain facts.

Store a positive monotonic run revision for explicit expected-version recovery.
Retry attempts may reset and a phase may remain unchanged through failures, so
neither is an adequate revision; do not substitute a wall-clock timestamp. The
worker and explicit retry operation must advance this revision transactionally
with state/counters and audit. A stale retry must conflict, not restart a newly
failed run without fresh review. That consumer remains required before enablement.

Reuse existing LeaseFields and bounded lease-shape checks. Keep nine nonnegative
observed deletion counters and an explicit phase; done requires final phase and
finish time. Worker implementation still must prove atomic lease/phase/counter/
audit advancement and zero residual rows, not infer it from these checks. Keep
safe house error codes and the existing finite retry model. No arbitrary table,
SQL selector, data body, key or transport appears in a retention request.

Add the Alembic model imports and advance only the isolated runtime schema head.
The current main checkout and developer schema stay on their accepted revision
until the coherent feature is ready. Existing migration tests check the new head
rather than hardcoding a superseded head in rollback-failure assertions. Historical
successful target revisions retain their original literal assertions.

Downgrade takes bounded exclusive locks on the two new tables and refuses if any
policy or run exists. This protects both approval history and an eventual replay
expiry fence from being silently discarded, including a concurrent approval.
Empty-table downgrade is allowed and preserves existing tables/data. These locks
are migration-only, not a new application lock mode or runtime table lock.

## Source-expiry protocol

[Checkpoint117](../117-source-expiry-machine-guards.md) amends
[ADR-0022](ADR-0022-fixture-completion-and-final-watermark.md): exact retries remain
unchanged before expiry; a persisted tenant/source RetentionRun makes owned
registration/read/complete/ingestion return fixed source_expired HTTP410. Any run
state fences access, including pending or failed cleanup, independently of the
current clock or policy. Authentication and source ownership precede the lookup;
lookup failure remains unavailable, never active. Retain source/completion
identity. Forwarder halts without ACK/checkpoint/quarantine advancement and never
creates a new simulation ID implicitly. An explicitly chosen new simulation ID
remains a separate reviewed source. Per-operation OpenAPI responses document the
five source-bound machine operations; browser authority is unchanged.

Enablement requires event/monitoring/export/investigation reads and workers to
enforce the same persisted fence in addition to these machine operations.
The current storage increment must not expose a policy switch or run API before
those guards and bounded worker exist. Positive evaluations, snapshots/witnesses,
alerts and retained human history pin source data even for resolved incidents.
No device action, incident closure or rule change can be used to make it eligible.

## Completed-source eligibility

The internal eligibility read checks the latest tenant policy, stable completion
digest and finalized watermark. It compares actual event, job, task, evaluation,
admission and negative-anchor coverage against the bounded reviewed source.
Pinned positive evidence survives closed investigations and missing alert links.
All age calculations use UTC server facts and an inclusive deadline. Latest
batch receive time includes new duplicate batches. The eventual authorized
producer must recompute under the transaction and lock order before inserting a
fence. Migration 0022 supplies tenant/source indexes for the scan and deletion
paths. [Checkpoint118](../118-source-retention-eligibility.md)

## Read and worker expiry guards

The persisted tenant/source run removes event rows from live queries, event
aggregates and CSV selection. A conflict with retained positive evidence makes
the whole evidence response unavailable, including the existing evidence bundle
and assistance readers. Snapshot anchors and witnesses bind the same source in
PostgreSQL. Dispatch and rule claims exclude fenced sources and check again when
validating a lease before processing or rescheduling. The producer still has
to acquire its writer and work-row locks and recompute eligibility.
[Checkpoint119](../119-source-expiry-read-and-worker-guards.md)

## Browser session lifecycle

[Checkpoint129](../129-browser-session-retention.md) adds the optional `expired_session_days` duration to the tenant policy. The existing version serializes edits to both durations. Session cleanup has its own bounded synchronous receipt. It preserves login audit references as historical IDs and leaves the older source-run fence semantics intact.

## Transactional retention approval

Current tenant administrators approve immutable expected-version policies.
Approval of a run locks the owned sensor and source after the tenant writer
head, then checks the bounded job and task rows under locks during eligibility.
The same transaction inserts the tenant/source run and its audit entry. A
scoped operation UUID allows safe reconciliation after a lost response.
A retry can return the original accepted run after the policy is disabled.
An audit or lock failure rolls back the fence. Public approval waits for a
bounded purge worker and explicit recovery.
[Checkpoint120](../120-transactional-retention-approval.md)

## Bounded purge and version-checked recovery

One transaction removes up to 500 fixed-phase source-owned leaves under a
current worker lease. Delete return values drive the durable counters. Audit,
phase and counters commit with deletion. Final phase and done status are
stored together after the residual check. An immutable accepted approval and
the replay fence survive a failed attempt or later policy change. A retry
requires current admin authority, a failed run and its exact positive bigint
version as a canonical decimal string. [Checkpoint121](../121-bounded-retention-purge.md)

## Administrator API and worker scheduling

The isolated branch exposes typed tenant administrator reads for current
policy, a bounded source page, selected eligibility and run status. Existing
browser authority and budgets protect these reads. Mutations also require the
approved Origin and an authenticated CSRF proof. Policy revisions and source
approval remain separate decisions. Run initiation rechecks eligibility under
lock, using the policy version the administrator reviewed.

The existing operator worker rotates across four detection queues and source
retention, and counts each retention action against the same tenant and job
budget. An idle retention precheck does not acquire the tenant writer head.
A due run is rechecked after acquiring that lock. Failed and outstanding
approved runs are included in the worker summary. Workspace context discloses
only the source-retention policy state, with approval details kept on the
administrator API. [Checkpoint122](../122-retention-admin-api-and-scheduling.md)

## Administrator Settings

The browser validates tenant, source, completion, policy and run identity when
opening a review or acknowledging a write. A reviewed policy change and a
single-source cleanup are independent approvals. The latter records a unique
request UUID and explains the irreversible fence before consent. A missing
acknowledgement leaves the proposed run ID available for a targeted read.
After an uncertain or rejected operation, the browser requests current records.
Any later write requires a fresh review. Counters and run revisions remain as
decimal strings. [Checkpoint123](../123-retention-settings.md)

## Restore coverage

An older database may lack an accepted source fence. Before reopening a
restored instance, operators compare it to a trusted current reference while
both runtimes are offline. The checker verifies complete bounded audit
chains, equal tenant scope, audit prefix lineage and matching immutable
source approval and completion bindings. It uses separate read-only
repeatable-read snapshots and emits only a reason or aggregate counts.
Fence coverage is a recovery prerequisite alongside existing authority
review and readiness. A missing fence requires newer authoritative recovery
material. [Checkpoint126](../126-retention-recovery-coverage.md)

A portable alternative captures verified audit prefix hashes and a canonical
digest of each tenant's immutable retention bindings. The accepted fingerprint
is retained separately from the record and both are protected before recovery.
With the exact accepted fingerprint, the checker can verify a candidate after
loss of the reference database. The proof applies through the selected capture.
Any later approval and remaining cutover authority require independent evidence.
[Checkpoint127](../127-retention-recovery-record.md)

An older physical base backup can recover a later source approval by replaying
a separately retained PostgreSQL WAL archive through a trusted named target.
This preserves the original approval, source identity and audit row together.
Missing WAL must prevent promotion. The portable record checks the resulting
fence before the existing recovery access and service checks.
[Checkpoint128](../128-retention-wal-recovery.md)

The browser-session cleanup receipt has its own immutable coverage binding
to the audit actor and original policy revision. Portable version 2 records
include this count and digest separately from the original source fences.
Legacy records require exact audit coverage and zero session receipts. The
same offline tool checks both retention classes without reopening the
application. [Checkpoint131](../131-browser-session-receipt-recovery.md)

Portable version 3 covers revoked sensor proof erasure on schema0024.
The receipt and its audit entry bind a precise set of retained credential
markers. Recovery compares their policy and revoked history, binds their
exact IDs to the receipt, and requires both proofs to be absent. An
older portable file requires the full audit and absence of credential
erasure receipts. [Checkpoint135](../135-revoked-sensor-proof-recovery.md)

## Heartbeat diagnostics

On schema0025 the independent administrator period defaults to disabled. Retain
the replay digest and all receipt identity, credential and clock facts. Only a
historical unpinned heartbeat with completed own and successor visibility jobs
and a terminal timer can qualify. The latest contact retains its diagnostic
projection. Check selection under the tenant writer lock held by heartbeat
acceptance and SYS-001 consequences. Clear the diagnostic fields together with
a tenant-bound receipt marker. Erasure, bounded count and audit commit in one
transaction. Guard downgrade after policy or erasure history. On schema0025, version 4 portable and direct recovery verify each marker's exact binding, absent diagnostics, current eligibility protections, policy and approval audit. Older records require full audit and zero heartbeat erasure receipts.
[Checkpoint140](../140-heartbeat-diagnostic-retention.md) · [Checkpoint141](../141-heartbeat-diagnostic-recovery.md)

## Private saved filters

Schema0026 puts the optional policy under the authenticated owner in each tenant.
The cutoff uses the last saved change. No-op saves and reads leave that clock
unchanged. The current role governs resource eligibility at execution. Every
owner can expire their own accessible filters, and an administrator has the
same owner scope. The tenant writer lock serializes changed state. A fresh
operation reference approves a server-selected batch of at most 100 filters.
A retry with the original policy revision returns the historical receipt.
Removal, minimal per-filter markers and aggregate audit commit in one transaction.
Names and filter predicates are absent from recovery markers, receipts and audit.
Keep downgrades blocked after policy history exists. Direct recovery and
portable version 5 bind approvals by tenant, owner and operation reference.
Check matching approval audit, exact policy and cutoff, exact marker membership
and absence of the marked filter. Event markers require the original allowance.
Earlier portable versions require a complete matching audit and zero saved-filter
expiry receipts.
[Checkpoint145](../145-saved-filter-retention.md) · [Checkpoint146](../146-saved-filter-recovery.md)

The private browser panel reviews an owner- and version-bound preview and
requires consent for each batch. It checks uncertain approvals by their original
reference. A recorded receipt keeps its owner scope after a policy change.
[Checkpoint147](../147-saved-filter-retention-ui.md)

## Investigation holds and closure

An administrator may place or release a hold on a manual, network or sensor
investigation. Hold revisions bind to the typed tenant-owned investigation
handle and the current human workflow version. Each new decision records an
operation reference, administrator, server time and reviewed versions.
Exact retries return the original receipt. The hold revision and minimized
audit commit together, independently of the human status and history chain.

Review requires intact human history. While a hold is active or the case is
open or under review, the retention age basis is absent. For an unheld,
resolved case, use the latest of human resolution time, the last case update
and the latest hold release. The hold persists across reopens. Machine
contact or recovery has separate provenance. A later policy and explicit
approval govern expiry. Existing evidence pins remain in force.

Direct comparison and portable version 6 verify each hold and release against
the typed case, reviewed version, successful audit actor and original operation.
The verifier requires an uninterrupted alternating sequence, nondecreasing case
versions and server times, and an exact set of revisions. Versions 1 through 5
require a complete matching audit and zero hold history. Schema rollback
continues to refuse any recorded hold history or approval audit. [Checkpoint151](../151-investigation-hold-recovery.md)

Administrator review binds consent to the typed investigation, expected
investigation version, expected hold revision and operation reference.
When delivery is uncertain the browser reads the exact receipt. A missing
receipt and matching versions allow renewed consent to the same operation.
Schema0027 promotion passed the protected local cutover. [Checkpoint154](../154-investigation-hold-local-promotion.md)

Schema0028 adds the optional closed-investigation period to the existing
versioned tenant policy. The timing review binds the current typed case,
hold and policy to a verified human closure, original receipt and audited
operation. An active hold or unresolved case excludes the age basis.
Use UTC server time and a cutoff inclusive at equality. Preserve original
automatic membership and detector identity through any subsequent expiry
decision. A timing result precedes a separate, evidence-checked approval
and durable retirement receipt. [Checkpoint155](../155-investigation-expiry-review.md)

Schema0029 records retirement by tenant, kind and investigation. Keep the typed
handle and original automatic grouping and alert links so workers can apply late
evidence and update sensor recovery. Exclude retired cases from analyst reads,
exports, aggregates and human mutations. Keep exact hold receipts independently
addressable. Expose the retirement write only after separate audited approval,
bounded content removal and exact recovery are verified.
[Checkpoint156](../156-investigation-retirement-boundary.md)

Schema0030 adds indexed single-case content removal and rollback refusal for an
audit-only approval. Bind consent to the exact reviewed age basis as well as the policy,
hold and human versions. The retirement transaction keeps original deterministic, hold
and structural audit references. It removes notes and manual links and replaces
human content and intent proofs in retained rows with fixed values. Commit the typed
receipt and its minimized audit binding with the removal. The public approval remains
gated by exact direct and portable recovery.
[Checkpoint157](../157-investigation-content-erasure.md)

Direct verification and format 7 bind each retirement and its exact audit to
the verified closure, redacted workflow history, retained detector references and
continued absence of removed content. Earlier formats require a complete audit
and zero retirement approvals. Restore uses the exact protected new reference.
[Checkpoint158](../158-investigation-retirement-recovery.md)

The public retirement POST requires explicit confirmation and the exact reviewed versions and clock. The current same-tenant administrator can look up the verified receipt after the case is hidden. An exact write retry is bound to the original approver. [Checkpoint159](../159-investigation-retirement-api.md)

Portable format 8 and direct comparison bind every original NET-003 positive
snapshot and its ordered witnesses for retired network investigations. Both
validate the original event-time and policy facts through the same scoped
projection as the investigator. Format 7 keeps its original digest recipe and
validates the structural evidence available at restore time. Use a trusted direct
reference or a format 8 record to compare exact window history.
[Checkpoint175](../175-retired-window-evidence-recovery.md)

The administrator source review traverses the positive match and automatic membership graph within the current tenant, then counts manual attachments and latest holds. Its bounded read is informational. Existing positive-evidence pins still block source expiry, and a later separate approval must recompute exact work, evidence, policy and hold facts. [Checkpoint176](../176-positive-evidence-dependency-review.md)

Schema 0033 adds a separate immutable positive-evidence period, unset by default.
The existing policy approval uses strict whole days, optimistic versioning,
the tenant writer and a minimized audit. Earlier periods and all evidence
pins retain their existing behavior. Rollback serializes with policy updates
and refuses recorded setting history, including an approval recorded only in
audit. A period alone leaves the positive-evidence graph protected.
[Checkpoint177](../177-positive-evidence-retention-period.md)

Positive evidence timing requires complete original source work, no attached
manual investigation or hold, and verified retirement of every automatic group
member. The administrator review verifies the relevant retirement proofs and
original detector history under the existing read lock. Its UTC age basis
includes subsequent retained source and detector activity. Reaching the period
gives timing evidence for future approval. Existing positive-source pins remain
in force. [Checkpoint178](../178-positive-evidence-retention-timing.md)

A verified positive timing review returns a versioned component digest for the
future typed approval. It binds the current tenant and policy, ordered source
completion and receipt facts, exact positive match membership, and verified
retirement proofs. The selected source and the wall-clock moment of reading do
not change the digest. A later distinct receipt changes it even at the same
server clock. Review confers no expiry authority.
[Checkpoint179](../179-positive-evidence-review-binding.md)

Schema 0034 binds positive-evidence approval state to the exact tenant policy
revision and duration, approving user, original source completions and typed
network retirements. The corresponding approval audit must agree with the
tenant, actor, operation and audit type. Each source and retired case may be
bound only once. The chosen source must be an approval member at commit.
The established verifiers refuse positive expiry history until their format
can prove it, and rollback refuses approval records and audit-only history.
[Checkpoint180](../180-positive-evidence-expiry-storage.md)

Schema 0035 makes the existing grouping keys unique among groups that can
receive new evidence. An ended network group is tied to a separately
approved positive expiry and its exact retired case and alert memberships.
The detector can create a successor in the same source-time bucket. The
prior group remains structurally readable to recovery and keeps its identities.
Normal human disposition and retirement leave grouping unchanged.
[Checkpoint181](../181-positive-expiry-network-grouping.md)

The approval service verifies exact current consent while holding the tenant
writer lock. The same commit binds the audited authority and reviewed scope,
writes the fences and ends the exact groups. Machine and human readers
respect the durable source fences. Historical validation can inspect retained
rows under the matching positive expiry operation and continues to enforce the
ordinary source fence. Operator routes follow proof of positive-expiry recovery.
[Checkpoint182](../182-positive-expiry-approval-and-fences.md)

Portable format 9 and direct comparison verify the exact approval, authorized
members, closed grouping, original source completion and retained evidence.
The older candidate may have a valid audit prefix and still be missing an
approval. Formats 1 through 8 require complete audit coverage and no positive
expiry authority. Recovering an approval preserves its source fence without
requiring the historical finding to remain the active group.
[Checkpoint183](../183-positive-expiry-recovery.md)

The administrator may submit explicit consent with the operation ID, current
policy version and reviewed component digest. Receipt reads are bodyless
and tenant scoped. Source eligibility returns the linked approval ID for
every member so a later session can recover the receipt. Unknown browser
outcomes use readback without automatically resending consent. Evidence
rows remain retained for recovery while bounded removal is developed.
[Checkpoint184](../184-positive-expiry-settings.md)

The internal erasure review starts from the verified current tenant's expiry
approval and complete audit lineage. It binds the original retained format 9
digest and exact primary-key-ordered contents of each removal phase. Its plan
lists match and witness rows before the snapshots and leaves, then reuses the
existing source cleanup phases. PostgreSQL RESTRICT and the original typed
approval protect the preserved source, completion, case and alert identities.
The worker's existing chunk primitive limits each owned selection to 500 rows.
Removal requires durable authorization and a restore verifier for partial and
complete progress. [Checkpoint185](../185-positive-erasure-plan.md)

Schema 0036 records a separate explicit erasure authorization after the
administrator verifies the current plan. It binds one plan per approved expiry,
including the per-phase row commitments, original retained digest and same-tenant
audit actor. Approval and audit commit together. A repeated operation must match
the actor and exact plan. The administrator's audit read projects the minimized
authorization hash. Format 10 and direct recovery verify the authorized,
still-retained row graph. Format 9 remains available when no erasure
authorization exists. The worker journal and protection across partially or
fully removed evidence follow. [Checkpoint186](../186-positive-erasure-authorization.md)

Schema 0037 journals a bounded prefix under a verified erasure authorization.
Before deletion, the transaction verifies the whole surviving phase against the
authorized count and commitment. It deletes at most 500 exact keys, confirms the
actual deleted bytes through the returned rows, and records the new prefix and
system audit in the same savepoint. The first chunk seals the preserved source
and closed grouping rows and the retired network detector and history bindings.
A stale worker step cannot delete another chunk. The current recovery path
refuses progress until it can verify each seal and surviving phase at restore.
[Checkpoint187](../187-positive-erasure-chunks.md)

Portable format 11 and direct snapshot comparison require exact journal progress.
Every recorded step binds to its ordered system audit and original authorized
phase. Completed phases must remain empty. Each current and later suffix must
reconstruct the original authorized hash from its verified prefix. The first
chunk seal preserves the original retained expiry digest and retired detector
proof while recovery rechecks the retained bindings. A copy with less verified
progress cannot satisfy a later trusted record. Format 10 still covers approved
but unstarted erasure. [Checkpoint188](../188-positive-erasure-recovery.md)

The existing worker schedules one bounded positive-evidence chunk at a time.
Only a separate, exact erasure authorization can queue removal. The tenant
writer lock, verified audit and committed journal govern each dispatch. A held
lock leaves work pending. Invalid audit lineage defers the tenant's erasure
work for the batch. A damaged operation rolls back and is reported while other
verified scopes can advance. The worker resumes from the exact stored prefix
on restart. [Checkpoint189](../189-positive-erasure-worker.md)

The administrator removal routes act on the authorized expiry ID. A reviewed
plan lists exact counts and binds the separate confirmed operation to its plan
digest. The same expiry reads back the verified authorization and progress after
an uncertain response or reload. Approved operations keep their original scope.
Progress is a projection of the verified journal and surviving row commitments.
[Checkpoint190](../190-positive-erasure-settings.md)

The combined schema 0030-to-0037 rehearsal preserves original fields, audit
and replay receipts in an owned clone. An active reader or recorded lifecycle
history prevents the protected downgrade. Encrypted format 11 restore retains
the exact cursor and resumes with the manual evidence pin in place.
[Checkpoint191](../191-combined-retention-upgrade-rehearsal.md)

Baseline and mapping dependency review preserves selector precedence. A
revision's selection window ends at the earliest effective start of any higher
version. State and declared expiry apply after selection. Retained references,
truncated identity evidence and overlaps with the approved fixture catalogue
remain visible when reviewing old configuration. Later publication preserves
the conservative warning for a matching historical truncation. Policy and consent govern any
later removal. [Checkpoint192](../192-configuration-retention-review.md)

Schema 0038 adds a nullable, default-disabled configuration revision period to
the same tenant-wide versioned policy. A rollback locks policy and audit tables
and refuses a recorded change. Review reads the policy and selector boundary
consistently with the dependencies. The clock starts after effective
supersession at the latest of the original publication, closing successor
publication and its effective start. The deadline uses whole UTC days. The
review and independent policy approval carry no expiry operation.
[Checkpoint193](../193-configuration-retention-timing.md)

The configuration review issues a versioned SHA-256 fingerprint when its
verified clock has a basis and all evidence and replay dependency checks are
clear. The bound facts include owned publication contents, successor, parent
version, device archive clock, exact policy, UTC deadline and sorted packaged
catalogue. Time passing across the deadline preserves the fingerprint. A later
approval must recompute it, verify elapsed time and independently record consent.
[Checkpoint194](../194-configuration-retention-review-binding.md)

Schema 0039 records exact configuration consent in the same transaction as
its typed audit. The tenant writer lock covers scope re-evaluation, one server
clock, prior operation lookup and publication. A revision and fingerprint permit
one approval. A new fingerprint may be approved without replacing old history.
A receipt binds original policy, actor, revision and audit. Existing recovery
formats refuse approval history until a coverage format can prove it.
[Checkpoint195](../195-configuration-retention-approval.md)

Direct comparison and optional portable format 12 cover the full recorded
configuration approval set. Each approval must verify against its exact audit
and retained publication, UTC age basis, scope and historical policy. Capture
commits to those facts in a tenant-scoped count and digest. Valid records without
configuration approvals retain the prior capture formats. Later execution still
requires current eligibility and replay checks. [Checkpoint196](../196-configuration-approval-recovery.md)

An administrator opens approval from the exact historical revision. The review
returns an operation identifier for the current fingerprint and one for the
latest recorded approval, ordered by tenant audit sequence. Readback verifies
the exact receipt and original scope. After an unknown outcome, the dashboard
checks the attempted operation before allowing another review. When the user
reopens the revision after a reload, saved receipts come from the server.
[Checkpoint197](../197-configuration-retention-dashboard.md)

A bounded removal preview rechecks the exact audited approval and all current
dependencies. It commits to the original revision contents and original
half-open selection window without modifying either. Removing a revision row
could restore an older selector result. Preserve a minimal header at the same
identity and version, and protect nonempty erased windows at source admission.
One bounded content change, explicit human confirmation, a typed receipt and
its audit must share a transaction after the storage and replay guards exist.
The recovery verifier must cover the resulting sanitized revision and fence.
[Checkpoint198](../198-configuration-erasure-plan.md)

Schema 0040 preserves the exact revision identity through an erased content
shape and a reciprocally bound erasure receipt. The receipt ties the same
typed approval to the exact audit and original plan and content commitments.
The authenticated sensor path refuses inclusive source ranges intersecting a
stored half-open erased selection window in the same tenant and segment.
Current recovery refuses erased history pending the next versioned verifier.
[Checkpoint199](../199-configuration-erasure-storage.md)

The configuration erasure writer operates in test environments pending
erased-state recovery. It binds the exact approved plan and explicit
administrator confirmation under the tenant writer lock. It removes only
approved leaf identifiers, clears the historical content and commits the
typed receipt and audit in the same bounded transaction. The receipt binds
the original decision and surviving selector header and verifies empty
baseline leaves. Its operation identifier supports recovery after an
interrupted response. [Checkpoint200](../200-configuration-erasure-transaction.md)

Direct comparison and portable format 13 bind the erased configuration
receipt, its original content commitment, surviving publication scope and
version lineage, and the independently verified audit events. Recovery
reconstructs the approved replay interval and refuses restored dependencies or
missing erasure coverage. Intact copies preserve matching format 12 records.
[Checkpoint201](../201-configuration-erasure-recovery.md)

Revision history lists a sanitized header in the original position when the
content was removed. The receipt reference is available to administrators.
In the isolated test workspace a separate confirmation submits one exact
removal operation after a verified approval. Uncertain responses reconcile
through the original operation reference. Reopening history loads the
durable receipt by its scoped reference.
[Checkpoint202](../202-configuration-erasure-dashboard.md)

## Inventory and source identity review

The administrator reviews the owned device or source root and its retained dependencies. Device review includes an approved baseline peer reference even when another device owns the baseline. Source review retains evidence and receipts in its report after ordinary or positive replay expiry. The review observes one database snapshot and supplies no consent, deletion or recovery authority. It preserves the replay identity and record references while the later lifecycle is designed. [Checkpoint204](../204-identity-retention-review.md)

## Identity periods and timing

Schema 0041 adds a default-disabled period for archived device identity and another for completed source identity. The device clock uses server-recorded archive time. Source timing requires the persisted finalization for its exact completion receipt. The returned timing is read beside retained references and replay state. A recorded duration or audited policy change protects the migration from rollback. [Checkpoint205](../205-identity-retention-periods.md)

## Exact identity review binding

The device and source dependency reviews bind the owned row, current policy, authoritative clocks, replay state, scoped retained references and the versioned fixture catalogue. Only a complete bounded review supplies a SHA-256 fingerprint. This proof records the review snapshot. Consent requires server-side revalidation under the tenant writer lock. [Checkpoint206](../206-identity-retention-review-binding.md)

## Required evidence and limits

Real PostgreSQL must reject foreign approval/source/completion, wrong enabled
period, early or invented deadlines, invalid leases/counters/progress and duplicate
source runs; preserve replay parents; pass empty/prior upgrades without model
drift; and refuse populated/concurrent rollback without data loss. Closed input
contracts must reject caller scope, authority, clocks and malformed periods.

Isolated UI, cutover and restore acceptance is recorded. The local
developer deployment leaves retention disabled. [Checkpoint125](../125-source-retention-local-promotion.md)
Broader release testing remains required.
All later entity classes, audit epochs/anchors, backup and external-copy policies
in MG-066-D1 remain required. Synthetic-only/agentless/no-payload and human-
investigation boundaries stay unchanged. No provider or external disclosure.

[Checkpoint116](../116-retention-storage-foundation.md) records actual native,
static and package evidence, preserved initial failure and all pending consumers.
The initial storage checkpoint left the developer app on its prior schema.
