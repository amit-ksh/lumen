# Traceability Matrix

[MG-104 documents](c001-mg104-intended-use-draft.md) map MG-104, OD-005 and OD-008 to a draft intended use, an [open impact questionnaire](c002-mg104-impact-assessment-questionnaire.md) and [conditional device-side gates](c003-mg104-conditional-device-side-gates.md) under [ADR-0059](adr/ADR-0059-regulatory-documentation-boundary.md). Not assessed. External gate open. No conformity, certification or classification claim.
[Checkpoint217](217-schema0044-upgrade-rehearsal.md) maps MG-066/067/098/103 and NFR-009/011/012 to protected upgrade, bounded rollback refusal, and exact combined archive recovery.

[Checkpoint216](216-audit-epoch-seal-dashboard.md) maps MG-056/066/067, FR-018/019 and NFR-007/009/011/012 to explicit scope confirmation and independent receipt and audit readback.

[Checkpoint215](215-audit-epoch-seal.md) maps MG-056/066/067, FR-018/019 and NFR-009/011/012 to exact seal intent, tenant isolation, atomic audit binding and portable recovery.

[Checkpoint214](214-audit-epoch-preview.md) maps MG-056/066, FR-018/019 and NFR-007/011/012 to a bounded, accessible tenant audit prefix preview with clock-order, tamper, bounds and dependency tests.

[Checkpoint213](213-device-removal-dashboard.md) maps MG-066/067, FR-008/009/014/019 and NFR-009/011 to exact confirmation, durable receipt rediscovery and scoped history preservation in the dashboard.

[Checkpoint212](212-device-erasure-and-recovery.md) maps MG-066/067, FR-008/009/014/019 and NFR-009/011 to exact device content removal, retained audit and replay lineage, and verified receipt recovery.

[Checkpoint211](211-retained-device-storage.md) maps MG-066, FR-008/009/014/019 and NFR-011 to typed retained device storage, historical reads and compatible review and recovery inputs.

[Checkpoint210](210-identity-erasure-preview.md) maps MG-066, FR-008/009/014/019 and NFR-011 to an exact administrator removal preview and preserved historical and replay references.

[Checkpoint209](209-identity-retention-approval-dashboard.md) maps MG-066, FR-008/009/014/019 and NFR-011 to verified administrator identity consent, original receipt discovery and policy-scoped approval.

[Checkpoint207](207-identity-retention-consent.md) maps MG-066, FR-008/009/014/019 and NFR-011 to exact consent, verified cleanup prerequisites, original audit provenance and safe retry. [Checkpoint208](208-identity-approval-recovery.md) adds MG-067/NFR-009 coverage for exact direct and portable format 14 verification and two encrypted restores.

[Checkpoint206](206-identity-retention-review-binding.md) maps MG-066, FR-008/009/014/019 and NFR-011 to precise owned identity review commitments and withholding a fingerprint when the review exceeds its scope bound.

[Checkpoint205](205-identity-retention-periods.md) maps MG-066, FR-008/009/014/019 and NFR-009/011 to separate identity periods, exact timing and protected schema rollback.

[Checkpoint204](204-identity-retention-review.md) maps MG-066, FR-008/009/014/019 and NFR-011 to the bounded, tenant-scoped inventory and source dependency reviews.

[Checkpoint203](203-schema0040-upgrade-rehearsal.md) maps MG-066/067/098, FR-008/009/014/018/019 and NFR-009/011 to guarded migration, completed evidence and configuration erasure recovery, and restored history reads.

[Checkpoint202](202-configuration-erasure-dashboard.md) maps MG-066 and FR-008/009/014/018/019 to exact browser confirmation and receipt recovery and retained revision headers for authenticated readers.

[Checkpoint201](201-configuration-erasure-recovery.md) maps MG-066/067, FR-008/009/014/018/019 and NFR-009/011 to erased publication verification, protected replay windows, independent recovery records and encrypted restore proof.

[Checkpoint200](200-configuration-erasure-transaction.md) maps MG-066, FR-008/009/014/018/019 and NFR-011 to current-plan confirmation, scoped erasure, exact audit receipt readback and race and rollback proof.

[Checkpoint199](199-configuration-erasure-storage.md) maps MG-066, FR-008/009/014/018/019 and NFR-011 to erased revision header preservation, scoped machine replay fencing, audit commitments and migration proof.

[Checkpoint198](198-configuration-erasure-plan.md) maps MG-066, FR-008/009/014/018/019 and NFR-011 to the scoped removal preview, selector continuity, catalogue checks and live browser contract.

[Checkpoint197](197-configuration-retention-dashboard.md) maps MG-066, FR-018/019 and NFR-011 to exact administrator approval, retained receipt discovery, keyboard consent and response-loss recovery.

[Checkpoint196](196-configuration-approval-recovery.md) maps MG-066/067 and NFR-009/011 to exact configuration approval recovery, retained publication and policy verification, and older copy refusal.

[Checkpoint195](195-configuration-retention-approval.md) maps MG-066, FR-018/019 and NFR-011 to the exact revision approval, verified readback and fail-closed recovery boundary.

[Checkpoint194](194-configuration-retention-review-binding.md) maps MG-066 and NFR-011 to the exact versioned configuration and catalogue fingerprint and tests for unchanged-count edits and ambiguous retained evidence.

[Checkpoint193](193-configuration-retention-timing.md) maps MG-066 and NFR-011 to versioned configuration retention policy, exact UTC timing and unchanged retained evidence dependencies.

[Checkpoint192](192-configuration-retention-review.md) maps MG-066, FR-008/009/014/019 and NFR-011 to exact revision ownership, retained event and mapping dependencies, and source-time overlap review.

[Checkpoint191](191-combined-retention-upgrade-rehearsal.md) maps MG-066/067/098 and FR-012/014/018/019 with NFR-009/011 to retained historical state, guarded migration, encrypted partial restore and exact resumed worker progress.

[Checkpoint190](190-positive-erasure-settings.md) maps MG-066, FR-012/014/018/019 and NFR-004/009/011 to administrator erasure consent, exact progress and durable receipt recovery through the application.

[Checkpoint189](189-positive-erasure-worker.md) maps MG-066, FR-012/014/018/019 and NFR-009/011 to bounded scheduling, exact tenant and authorization guards, restart from durable progress and scope-safe failure reporting.

[Checkpoint188](188-positive-erasure-recovery.md) maps MG-066, FR-012/014/018/019 and NFR-009/011 to exact receipt reconciliation, surviving row commitments, direct and portable restore, and resuming the correct chunk after restoration.

[Checkpoint187](187-positive-erasure-chunks.md) maps MG-066, FR-012/014/018/019 and NFR-009/011 to the exact transactional removal, monotonic restart cursor, preserved source lineage and audited system progress.

[Checkpoint186](186-positive-erasure-authorization.md) maps MG-066, FR-012/014/018/019 and NFR-009/011 to exact destructive consent, persisted phase commitments, monotonic audit, and direct and portable pre-execution restore verification.

[Checkpoint185](185-positive-erasure-plan.md) maps MG-066, FR-012/014/018/019 and NFR-009/011 to tenant-scoped erasure preparation, exact row provenance, bounded rollback, successor preservation and recovery refusal after unjournaled removal.

[Checkpoint184](184-positive-expiry-settings.md) maps MG-066, FR-012/014/018/019 and NFR-004/011 to tenant-scoped operator approval, immutable receipt discovery, generated wire contracts and keyboard and accessibility checks for lost-response reconciliation.

[Checkpoint183](183-positive-expiry-recovery.md) maps MG-066/067, FR-012/014/018/019 and NFR-009/011 to original approval and retained evidence verification, older backup refusal and an encrypted PostgreSQL restore rehearsal.

[Checkpoint182](182-positive-expiry-approval-and-fences.md) maps MG-066, FR-012/014/018/019 and NFR-011 to exact current administrator consent, approval and audit rollback, scoped receipt readback and source replay exclusion.

[Checkpoint181](181-positive-expiry-network-grouping.md) maps MG-066, FR-012/014/018/019 and NFR-011 to same-bucket fresh grouping, duplicate replay, exact historical scope and bounded rollback.

[Checkpoint180](180-positive-evidence-expiry-storage.md) maps MG-066, FR-012/018/019 and NFR-011 to the bound approval cutoff, tenant-owned audit and member references, and guarded migration and recovery.

[Checkpoint179](179-positive-evidence-review-binding.md) maps MG-066, FR-012/018/019 and NFR-011 to the exact positive-evidence review binding, same-clock receipt invalidation, source scoping and policy version changes.

[Checkpoint178](178-positive-evidence-retention-timing.md) maps MG-066, FR-012/018/019 and NFR-011 to the positive-evidence age basis, server clock precision, historical evidence rejection and the shared source-completeness check.

[Checkpoint177](177-positive-evidence-retention-period.md) maps MG-066, FR-018/019 and NFR-011 to the separately configured positive-evidence period, administrator consent, minimized audit, schema upgrade and preservation of protection.

[Checkpoint176](176-positive-evidence-dependency-review.md) maps MG-066, FR-012/018/019 and NFR-011 to bounded positive-evidence dependencies, hold and retirement transitions, tenant isolation and continuing cleanup refusal.

[Checkpoint175](175-retired-window-evidence-recovery.md) extends MG-066/067, FR-012/018/019 and NFR-009/011 with scoped positive-window witness validation, exact versioned original evidence binding and actual isolated recovery.

[Checkpoint174](174-connection-volume-capacity.md) records MG-098/099, FR-006/014/018 and NFR-008 evidence for repeated legacy and configured volume load, exact historical rule results, replay, completion and the retained five-second conservative latency bound on the pinned four-worker synthetic profile.

[Checkpoint173](173-approved-demo-service-recovery.md) adds MG-005 and NFR-001/005/007/009/011 operational evidence for restoring the approved services, current runtime/schema ownership, thirteen readiness checks, live role/accessibility review and preserved audit/retirement state under unchanged production budgets.

[Checkpoint172](172-volume-upgrade-rehearsal.md) adds MG-098/067/103 and FR-014/018/019, NFR-009/011 evidence for a combined historical-schema upgrade, exact empty rollback, immutable approval-history protection, a second encrypted restore, restored role scope and current worker compatibility.

[Checkpoint171](171-encrypted-volume-restore.md) adds MG-098/067/103, FR-014/018/019 and NFR-009/011 evidence for actual encrypted logical restoration, exact volume/history/configuration, portable retirement checks, counter-tamper refusal and restored role boundaries.
[Checkpoint170](170-volume-forwarder-acceptance.md) adds MG-098, FR-014/018 and NFR-003/006/009/011 evidence for ordinary volume forwarding, exact counter preservation, CLI crash/restart, original batch replay and unchanged detection identities.
[Checkpoint169](169-cited-local-volume-assistance.md) extends MG-098 and MG-070/074, FR-014/021 and NFR-003/004/010 with local volume explanation, scoped citations, numerical-claim rejection and guarded provider fallback. MG-075 live conformance remains open.
[Checkpoint168](168-original-volume-evidence-dashboard.md) adds MG-098, FR-014/018/019 and NFR-003/004/006 evidence for original volume facts, alert/incident filters, role restrictions, malformed response recovery and desktop/mobile accessibility.
[Checkpoint167](167-baseline-volume-dashboard.md) adds MG-098 and FR-014/018/019, NFR-003/004/006 coverage for exact administrator review, acknowledgement mismatch, explicit disabling and immutable policy history on desktop and mobile.
[Checkpoint166](166-connection-volume-runtime.md) adds MG-098 and FR-014/018/019, NFR-003/006/009/011 coverage for deterministic volume boundaries, original-policy dispatch, roles, replay, workers and exact retired evidence. Dashboard and assistance acceptance follow.
[Checkpoint165](165-connection-volume-publication-api.md) adds MG-098, FR-014/018/019 and NFR-003/006 evidence for explicit limit publication, exact decimal readback, immutable history, role denial and inherited-value concurrency protection.

[Checkpoint164](164-investigation-retirement-local-promotion.md) adds NFR-009/011 and FR-016/018/019 evidence for the protected shared developer upgrade, disabled policy, readiness and live desktop/mobile role acceptance.

[Checkpoint163](163-connection-volume-policy-storage.md) adds MG-098 storage evidence for immutable per-connection limits, null upgrade behavior and protected rollback. Full volume detection acceptance follows its linked implementation plan.

[Checkpoint162](162-retirement-network-evidence-recovery.md) adds FR-014/019 and NFR-009/011 evidence for consistent original match validation in API reads, direct restore comparison and portable recovery, including the NET-003 admission.

[Checkpoint161](161-investigation-retirement-upgrade-rehearsal.md) supplies NFR-009/011 evidence for physical restoration of the policy and receipt, protected rollback and rejection of an older restore point.

[Checkpoint160](160-investigation-retirement-dashboard.md) adds dashboard acceptance for FR-016/018 and NFR-009/011. A lost approval response leads to a read of the original operation. A missing receipt requires fresh consent for an identical retry.

[Checkpoint159](159-investigation-retirement-api.md) adds FR-016/018 and NFR-009/011 evidence for explicit public approval, scoped receipt recovery and response-loss reconciliation.

[Checkpoint158](158-investigation-retirement-recovery.md) adds FR-016/018 and NFR-009/011 evidence for direct and portable exact recovery after approved investigation erasure.

[Checkpoint157](157-investigation-content-erasure.md) adds FR-016/018 and NFR-009/011 evidence for real transactional content removal, minimized receipt audit, worker clock freshness and replay protection.

[Checkpoint156](156-investigation-retirement-boundary.md) adds FR-016/018 and NFR-009/011 evidence for retired case visibility, original detector references, stale human operations and blocked unverified recovery.

[Checkpoint155](155-investigation-expiry-review.md) adds FR-016/018 and NFR-011 evidence for typed timing review, the separate immutable policy, and the retained evidence graph.

[Checkpoint154](154-investigation-hold-local-promotion.md) adds local FR-016/018 and NFR-009/011 evidence for protected migration, scoped hold review, and audit continuity.

[Checkpoint153](153-schema0027-cutover-rehearsal.md) adds NFR-009 and NFR-011 evidence for schema0027 preservation, version 6 restore verification and guarded rollback.

[Checkpoint152](152-investigation-hold-ui.md) adds FR-016/018 and NFR-011 evidence for administrator hold and release review with explicit approval, role scope and exact receipt recovery.

[Checkpoint151](151-investigation-hold-recovery.md) adds NFR-009/NFR-011 evidence for complete hold and release recovery on schema0027, including audit, typed case and reviewed version binding.

[Checkpoint150](150-investigation-retention-holds.md) adds FR-016/018 and NFR-011 evidence for current administrator scope, independent hold state, versioned closure timing and transactional audit. Exact hold recovery remains open under NFR-009.

[Checkpoint149](149-saved-filter-retention-local-promotion.md) adds NFR-009/NFR-011 evidence for exact developer cutover, default-disabled owner scope, live role and accessibility checks and version 5 recovery.

[Checkpoint148](148-schema0026-cutover-rehearsal.md) adds NFR-009/NFR-011 proof of exact clone restore and early rollback, preserved tenant policy and an owner-bound approval after upgrade.

[Checkpoint147](147-saved-filter-retention-ui.md) adds NFR-011 browser evidence for personal saved-filter policy and consent, owner-bound receipt reconciliation and same-reference retry.

[Checkpoint146](146-saved-filter-recovery.md) adds NFR-009/NFR-011 evidence for exact private saved-filter erasure receipt and marker coverage, including rejection of a resurrected filter.

[Checkpoint145](145-saved-filter-retention.md) adds FR-018/NFR-011 evidence for private saved-filter expiry with current role checks, minimal markers and atomic audit. NFR-009 exact recovery remains open for this class.

[Checkpoint144](144-heartbeat-diagnostic-local-promotion.md) adds NFR-009/NFR-011 live cutover, version 4 recovery and default-disabled heartbeat Settings evidence.

[Checkpoint143](143-schema0025-cutover-rehearsal.md) verifies NFR-009/NFR-011 clone restore, data preservation, guarded rollback and replay after erasure.

[Checkpoint142](142-heartbeat-diagnostic-settings.md) adds NFR-011 Settings evidence for heartbeat policy, separate bounded approval, same-reference reconciliation and durable receipt lookup.

[Checkpoint141](141-heartbeat-diagnostic-recovery.md) adds NFR-009/NFR-011 evidence for exact heartbeat erasure approvals and marker membership, with FR-003 replay and SYS-001 history preserved through an offline-reference WAL restore.

[Checkpoint140](140-heartbeat-diagnostic-retention.md) adds NFR-011 heartbeat diagnostic cleanup evidence with FR-003 replay and FR-013 SYS-001 evidence preservation.

[Checkpoint139](139-auth-rate-bucket-retention.md) adds NFR-011 evidence for reclaiming bounded, expired HMAC-keyed infrastructure buckets while preserving active authentication windows.

[Checkpoint138](138-revoked-sensor-proof-local-promotion.md) adds NFR-009/NFR-011 evidence for the protected local cutover, version 3 coverage and live default-disabled Settings.

[Checkpoint137](137-schema0024-cutover-rehearsal.md) adds NFR-009 and NFR-011 pre-promotion evidence for exact restore, data-preserving upgrade, guarded rollback and retained historical lineage after proof erasure.

[Checkpoint136](136-revoked-sensor-proof-settings.md) adds NFR-011 administrator Settings evidence for an independent credential retention period, explicit bounded approval, same-reference reconciliation and durable receipt lookup.

[Checkpoint135](135-revoked-sensor-proof-recovery.md) adds NFR-009 and NFR-011 recovery evidence for credential erasure receipt identity, retained markers, absent proofs and the original audit and policy binding.

[Checkpoint134](134-revoked-sensor-proof-retention.md) adds NFR-011 evidence for tenant-bound erasure of revoked sensor proof material, preserving credential lineage and active sensor authority. Recovered receipt coverage and the administrator browser flow remain required.

[Checkpoint133](133-browser-session-retention-local-promotion.md) adds NFR-009 and NFR-011 shared-developer evidence for the protected cutover, preserved data, disabled default, read-only administrator inspection and viewer denial.

[Checkpoint132](132-schema0023-cutover-rehearsal.md) adds NFR-009 and NFR-011 evidence for a protected developer snapshot, additive schema upgrade, exact pre-approval rollback and preserved receipt authority. Shared promotion still needs verification.

[Checkpoint131](131-browser-session-receipt-recovery.md) adds NFR-009 and NFR-011 recovery evidence for browser-session receipts, their policy binding, tenant scope and audit lineage. Coordinated promotion still needs verification.

[Checkpoint130](130-browser-session-retention-settings.md) adds NFR-011 browser evidence for independent browser-session retention, separately approved cleanup and receipt reconciliation. Restore and promotion evidence remain required.

[Checkpoint129](129-browser-session-retention.md) adds NFR-011 evidence for a bounded browser-session cleanup with explicit policy, tenant authority, a durable receipt and preserved audit history. Browser verification is tracked in checkpoint130. Promotion still needs verification.

[Checkpoint128](128-retention-wal-recovery.md) verifies PostgreSQL recovery through source expiry
approved after a base backup. A separately retained WAL archive recovers
the exact named target while the original database is unavailable.
Managed archive custody, scheduling and broader release gates remain open.

[Checkpoint127](127-retention-recovery-record.md) adds a portable record for offline fence verification
when the reference database is unavailable. An independently trusted
fingerprint authenticates the selected capture. Later approval reconciliation,
managed recovery and the remaining retention policies stay open.

[Checkpoint126](126-retention-recovery-coverage.md) adds an offline check for retention fence coverage
against a trusted current database. It rejects an older restore that lacks
an approved fence and checks audit lineage, tenant scope and immutable
source and completion bindings. Managed recovery and later retention
policies remain open.

[Checkpoint125](125-source-retention-local-promotion.md) promotes the verified source-retention workflow
to the local developer app on schema0022. Its exact protected backup, historical
row and index preservation, disabled default, live authority and readiness
are verified. Later retention policies and full release gates remain open.

[Checkpoint124](124-source-retention-deployment-rehearsal.md) verifies the isolated source-retention schema
cutover and recovery of an approved partial purge. A post-approval backup
preserves the expiry fence, and the worker finishes the same run after
restore. Developer promotion, older-backup reconciliation and all later
retention classes remain open.

[Checkpoint123](123-retention-settings.md) adds the light Hugeicons administrator workflow for
reviewing source policy and eligibility, approving expiry and resuming a
failed run. Isolated deployment rehearsal and all later retention classes
remain open.

[Checkpoint122](122-retention-admin-api-and-scheduling.md) connects the source-retention API and the bounded
worker on the isolated MG-066 branch. Administrator policy, candidate, approval,
status and retry use the browser session and tenant authority. The settings
workflow and coordinated rollout remain open.

Checkpoint121 implements internal bounded source deletion, audited progress,
lease checks and explicit administrator retry. Public routes, worker scheduling,
settings and rollout remain open. [Checkpoint121](121-bounded-retention-purge.md)

Checkpoint120 adds expected-version policy approval and transactional,
tenant-owned run and audit creation with locked eligibility and safe retry
of approval. The cleanup worker, explicit recovery and admin settings remain
open. [Checkpoint120](120-transactional-retention-approval.md)

Checkpoint119 enforces source expiry for event reads and aggregates, event
export, positive evidence and bundles, and dispatch and rule workers. Authorized
run creation, audited deletion, explicit recovery and admin settings remain open.
[Checkpoint119](119-source-expiry-read-and-worker-guards.md)

Checkpoint118 adds tenant-scoped completed-source eligibility, exact reviewed
work coverage, evidence pins, UTC age and source indexes. Rollout waits for the
remaining read and worker fences, audited purge, retry and admin API/UI.
[Checkpoint118](118-source-retention-eligibility.md)

[Checkpoint117](117-source-expiry-machine-guards.md) verifies the restored
Docker/app environment and finishes the original main native gate:1946 pass,
4 capacity deselected. The isolated retention branch now fences all five
source-bound machine operations on persisted expiry; auth/tenant ordering,
Forwarder halt and exact pre-expiry receipts are preserved. No producer or
retention switch is enabled; all read/worker consumers, eligibility, cleanup,
admin API/UI and every later MG-066 entity remain required. Developer schema20
and data stay unchanged. Complete feature/image/egress/release gates remain open.

[Checkpoint116](116-retention-storage-foundation.md) qualifies the isolated
MG-066 storage/request foundation under [ADR-0045](adr/ADR-0045-source-retention-state.md).
Final56 cases pass on a separate owned PostgreSQL instance; all51 old-table rows
survive migration, tenant/completion/approval and expiry/lease/version constraints
hold, and guarded rollback/pinned parents/DST checks pass. Static159-source,
format290, unchanged78/69 OpenAPI and API package/archive checks pass. Runtime
eligibility/fences/worker/API/UI and full retention remain unimplemented. Main
stays on accepted schema20 while full native session92270 continues; all retained
feature/image/egress/release commitments remain open.

[Checkpoint 115](115-retention-plan-and-native-qualification.md) records the
[retention implementation plan](mg066-retention-plan.md): actual 51-table/131-FK
source review, expiry/replay fencing, evidence pins, server clocks, bounded work
and the complete entity lifecycle. Retention is not implemented or enabled.
A mandatory full PostgreSQL/API gate is running from bc6c094 in existing owned
test schemas; its exact session and evidence paths are in the checkpoint. Do not
restart a live gate or claim a pass from the earlier non-PostgreSQL result.
All image, external-disclosure and full retained acceptance gates remain open.

[Checkpoint 114](114-siem-cli-disclosure-boundary.md) fixes rejected CLI argument
value disclosure using strict standard-library parsing and fixed error output.
The independent 0e84539 proposal/boundary increment is integrated without enabling
stored application-data egress. All 186 affected cases, repository Python static
checks and 157-file strict typing pass. Actual approved fixture CLI replay returns
verified_existing, retains one exact original document and adds one private receipt
pair; all 13 service checks pass. Full regression evidence is in the checkpoint.
MG-111 image remediation, MG-084 application-source approval and every retained
feature/release gate remain open.

[Checkpoint113](113-siem-guava-remediation-candidate.md) verifies publisher inputs
and rejects an uncoordinated Guava replacement at its strict binary-API gate:
32.0.1-jre reports37 incompatible classes,33.4.0-jre35; both failureaccess upgrades
pass. No candidate/image pin/library/module changes. Authenticity is not runtime
compatibility and these reports do not prove an actual receiver failure. Full
MG-111/R-033 remediation and all original findings remain open. Actual same-ID
MediGuard containers/native services are restored after observed stop;13 readiness
checks pass. The independent disclosure work and actual CLI-leak fix are next.

[Checkpoint112](112-local-siem-receiver.md) now verifies actual approved local
Elastic/ECS fixture delivery: trusted TLS, private create_doc/read key,201/exact
readback,409/replay, one document, indexed clocks/counters and401/403/CA negatives.
Compose recreation preserves data/key authority and another exact replay. The
receiver stays on127.0.0.1:9200 with read-only Linux0400 secrets. Image assessment
retains16 HIGH/12 MEDIUM findings, blocking release under MG-111/R-033; actual
CycloneDX1030 components validates. No image/full-release acceptance. General authenticated
application-data SIEM export and every retained gate remain required.

[Checkpoint111](111-synthetic-siem-sender-integration.md) integrates the independent
MG-084 fixture-only sender from1a8b174 into the current primary application. Fixed
HTTPS loopback9200, private API-key/CA, durable intent/result and create-only exact
readback are preserved.132 sender/adapter cases and current static checks pass;
full regression/security/preservation evidence is recorded in the checkpoint.
Docker recovery resolves the former disk/engine blocker but does not establish
a receiver or live TLS/key/delivery/image acceptance. General application-data
SIEM export and all retained feature/release gates remain required.

[Checkpoint108](108-assistance-api.md) and [checkpoint109](109-assistance-review-ui.md)
locally implement MG-074: authenticated prepare/wait/fresh authorization, cited
provider-free explanation, retained source inspection, human draft editing and
explicit ordinary note save. Native scope is50 initial passes plus the corrected
wire case (182 samples/69 operations), not one51-green run.996 non-PostgreSQL and
337 client cases pass. Broader analyst56 passes precede three reproduced review
findings; scoped post-fix10 desktop/mobile journeys pass. Final pinned build,
static/security/preservation evidence is recorded in checkpoint109. AI remains
disabled. MG-075, MG-084 live delivery, MG-099/107/109 and every retained P1/P2,
capture/independent release gate remain. Docker restores a point-in-time backup,
not later unbacked changes.

[Checkpoint106](106-evidence-grounded-assistance.md) implements the local MG-071/
072/073 backend under ADR-0042: exact minimized claims, verified cited rendering,
optional bounded Gemini transport and atomic deterministic fallback. Final978
non-PostgreSQL regressions and153 installed-wheel/source-archive AI/configuration
cases pass with zero failures/skips. Python lint/format280 files, strict154-source
types, unchanged77/68 contracts, three offline packages and79-package zero-finding
Python audit pass. API-only production dependencies support the actual synthetic
HTTP journey without pytest/jsonschema. All86 dependency identities remain.
MG-074 public auth/tenant/CSRF/prepare-wait-revalidate and human review/edit/save,
MG-075 reviewed enablement and full release gates remain. AI is disabled, no
stored credential is read, and no live provider request is made. The separate
Sol High chat owns MG-084; primary owns AI and application-wide qualification.
Local synthetic-lab demo is the release target, not full retained-feature or
pilot/production acceptance. Final preservation/secret/readiness/commit evidence
is recorded in the checkpoint and continuation ledger.

[Checkpoint105](105-ocsf-ecs-integration.md) locally integrates the independent
MG-083 OCSF1.6.0/ECS9.2.0 adapter on top of checkpoint104. Primary853 functional
cases and114 installed-wheel/source-archive adapter cases pass, zero skips or
warnings. Whole Python static checks,151-source typing, unchanged77/68 contracts,
three package builds and79-package zero-advisory audit pass. All81 existing package
identities remain; five test packages are absent from production. Delivery and
external destination authorization remain MG-084. Final preservation,13 readiness
checks and23-file zero-finding secret scan pass. The local checkpoint commit is
identified in Git history; no sprint/tier/release acceptance is inferred.

[Checkpoint104](104-local-evidence-bundle.md) locally verifies the bounded MG-070
evidence bundle and original selected-fact integrity:1630 backend tests,50 analyst
browser cases with zero retries,309 clients, static/contracts/package/build and
fresh74-Python/536-web zero-advisory audits pass on unchanged509 source inputs.
The actual API/web reload passes13 readiness checks and an authenticated viewer
reads a typed mixed bundle from the preserved synthetic developer data. The first
49/1 browser failure is retained; its rate-limit rejection did not recur under
sanitized observation, so its exact budget cause remains MG-099. Final staged
checks and the checkpoint commit follow. MG-071-075, every retained feature and
all independent/provider/image/Zeek/load release gates remain open.

[Checkpoint103](103-positive-evidence-integrity.md) locally corrects selected
positive-evidence policy/port/type/TCP/state/reason contradictions while preserving
historical facts. Final132 native,50 analyst browser and309 client checks pass;
actual API/worker/web restoration passes all13 readiness checks without schema,
query, detector, contract or dependency changes. Earlier failures and unresolved
MG-099 resource/login variation remain recorded. Full release and retained scope
remain open; MG-070 local evidence bundle is next.

[Checkpoint102](102-postgresql-security-update.md) locally qualifies PostgreSQL18.7
and preserves all52 tables/520 original rows, role authority, database OID, named
volume/private files/stash and schema0020 during the actual33.40s developer
upgrade. All1437 backend,252 browser,309 client and fresh21-case capacity checks
pass; thirteen restored readiness checks and a completed worker sweep pass.
The original shared capacity failure, image507 findings and all retained release/
feature gates remain open. Next: confirmed shared-read MG-110, then MG-070.

[Checkpoint101](101-prolonged-postgresql-outage.md) locally qualifies prolonged
owned PostgreSQL outages using the existing installed API/worker/forwarder journey.
All eight native cases pass in1916.93s driver: four original brief variants and
four prolonged variants across NET-001/NET-003 and both admission interruption
modes. Real prolonged observations span94.34-94.40s with nine probes each. Every
original batch/evidence/human/session/tenant/audit assertion remains. Ruff/format
and all13 readiness checks pass; all406 frozen source hashes match and owned
containers/volumes are removed. Only test/documentation changes; no production,
schema, dependency or policy change. Collection confirms four capacity cases,
not a new full backend/capacity execution. Broader MG-099/resource/native/live,
runtime/SBOM, independent release and all retained feature gates remain open.

[Checkpoint100](100-safe-formatted-note-ui.md) locally verifies the safe
formatted-note UI under ADR-0039. Plain text stays literal; explicit Markdown
requires immutable canonical-source/preview review before save. All 309 client
cases and all 252 Chromium desktop/mobile cases pass, with zero browser retries
and owned cleanup (851.11s driver). Final production static/type checks, format,
build, the 536-dependency zero-advisory web audit and 13 restored readiness checks
pass. All 406 tested source hashes match; four final screenshots were inspected.
Earlier failed runs, Unicode/cost fixes and test setup/paging/response-cache fixes
remain recorded. The original intermittent transport/resource cause is unproven
and remains MG-099 qualification work. Saved filters and richer notes are locally
implemented across checkpoints97-100; full release, sprint, tier and application
acceptance remain open. Every retained feature and external gate is preserved.

[Checkpoint99](99-safe-note-format-api.md) implements the richer-note API/storage
dependency under ADR-0039: explicit persisted format, old plain-note/proof
compatibility, additive migration0020 and guarded downgrade. All1,432 selected
functional cases,306 clients,178 real wire samples and222 complete native
Chromium desktop/mobile cases pass. Whole-source scan666/zero and inventory/link/
preservation evidence are recorded in state. The actual formatted composer/preview/
renderer remains next under MG-097. Every retained feature and release gate stays;
no whole issue, sprint, tier or application goal closes from this API increment.

[Checkpoint98](98-private-saved-filter-ui.md) implements the private saved-filter
browser workflow under ADR-0038: real event/alert/incident predicates, reload,
versioned apply/replace/delete, exact ownership/receipt/readback and stable unknown-
outcome review. Light Hugeicons controls retain current roles, safe names and
keyboard focus. All305 client cases, static/format/build and all222 distinct
native cases pass across recorded source-bound runs (194 unchanged broad passes
plus28 complete corrected identity cases); the broad221/one failure is retained,
without an uninterrupted full-green claim. Exact acceptance is recorded in state. MG-097 richer safe notes and every retained
CP9/CP10/P1/P2/release commitment remain. No whole issue, sprint or application
completion is inferred from this increment.

[Checkpoint97](97-private-saved-filter-api.md) implements the private saved-filter
server under ADR-0038: tenant/user/resource ownership, 50/resource, closed reused
predicates, versioned CRUD, migration0019 and minimized transactional audit.
Final domain/foundation106 and all 200 native application cases pass. The broad
regression records 651 passes and one schema-inventory failure corrected in the
complete foundation rerun; no uninterrupted all-green broad run is claimed.
MG-097 saved-filter UI and richer notes remain next; every release/P1/P2
commitment remains. No whole issue, sprint, tier or application goal closes.

[Checkpoint96](96-selected-metadata-csv-ui.md) closes local FR-023/MG-082 CSV
implementation acceptance under ADR-0037: current-page/role selection, ordered
receipt and byte/hash guards, real file/audit readback, all incident kinds,
corrupt-reply rejection, duplicate activation and late-context cancellation.
FR-018/019 and NFR-005/006/007 retain native security/accessibility evidence.
All 276 client and 200 application cases pass; MG-097 and every release/P1/P2
commitment remain. R-030 and finite-browser/independent assurance risks stay open.

[Checkpoint95](95-selected-metadata-csv-api.md) maps FR-023/MG-082, FR-018/019,
NFR-002/003/006/012 and R-030 to ADR-0037, the selected metadata export endpoint,
strict generated contracts, all-or-nothing tenant reads, literal CSV cells and
transactional minimized audit. All 1,317 selected functional cases pass across recorded segments;
real selection/download UI acceptance remains required. No retained requirement
or external release gate is removed.

[Checkpoint94](94-reviewed-runtime-input-sbom.md) extends MG-107/064/065, ADR-0020 and R-029 with
reviewed-input CycloneDX output, full original finding preservation, exact OCI
index/config/platform/layer bindings, official-schema red/green and CLI tamper
rejection. Composition/advisory assessment remains incomplete and every retained
feature/release commitment remains; no VEX or applicability waiver is added.

[Checkpoint93](93-generated-input-component-catalog.md) extends MG-107/064/065, ADR-0020 and R-029 with 1,042
configured-project mappings, 21 pinned source identities, 17 version declarations
and 11 vendored file groups. Exact local patch inputs and unknown versions remain
explicit. Complete transitive embedded SBOM/advisories/release and every retained
feature commitment remain; no runtime or applicability assurance is inferred.

[Checkpoint92](92-compiler-header-attribution.md) extends MG-107/064/065, ADR-0020 and R-029 with 845
versioned system-header owners, 84 source-byte matches and two generated-byte
matches, plus fail-closed ownership/provenance cases. Input provenance does not
establish runtime reachability or vulnerability disposition. Complete embedded
SBOM/release and all retained feature commitments remain.

[Checkpoint91](91-compile-input-provenance-and-retention.md) extends MG-107/064/065,
ADR-0020 and R-029 with 1,379 runtime compilation units/4,337 inputs, exact copied-
archive matches, assertion/missing-image negatives and local image-loader red/
green. Complete component/advisory/retention/release and retained feature scope
remain. Historical fixture line-ending representation is explicit.

[Checkpoint90](90-locked-runtime-packaging.md) extends MG-107/064/065, ADR-0020
and R-029 with maintained locked runtime/package preservation, ten qualification/
seven native checks, four header replay runs/three negatives and same-DB scans.
All 12 full scanner findings/two HIGH-rated IDs, compiled embedded inventory,
artifact retention, release and every retained feature commitment remain.

[Checkpoint89](89-source-staging-verification.md) extends MG-107/064/065,
ADR-0020 and R-029 with a successful complete source recipe, staged version/core
SQLite, nine fresh native checks and exact installed CMake-transformation
provenance. Locked runtime/strict parity/compiled SBOM/advisory/release and every
retained feature remain required. Safe local restoration passes all 13 checks.

[Checkpoint88](88-binpac-literal-bounds.md) extends MG-107/064/065, ADR-0020 and
R-029 with exact BinPAC compiler failure, malformed-class-input sanitizer repro,
checked bounds/ownership correction and real component release/ASan/guard checks.
No product exploitability, CVE or whole-source/runtime acceptance is inferred.
All remaining source/compiled SBOM/advisory/release and retained features remain.

[Checkpoint87](87-source-repository-metadata.md) extends MG-107/064/065, ADR-0020
and R-029 with version/commit/module/patch-derived repository metadata, identity/
root negatives, deterministic actual preparations and real helper/configure
checks. Complete compilation/runtime/compiled SBOM/advisory/release and the full
retained feature ledger remain. No clean Git checkout is inferred.

[Checkpoint86](86-linked-source-build.md) extends MG-107/064/065, ADR-0020 and R-029
with actual linked CAF harness crash diagnosis and required initialization,
release/sanitizer-TU runs and NDEBUG rejection. These verify the regression,
not full source/runtime/compiled SBOM or release acceptance. All retained scope
and prior advisory findings remain required.

[Checkpoint85](85-maintained-zeek-source-build.md) extends MG-107/064/065, ADR-0020
and R-029 with 5,617 declared compiler-text files, checked source identities,
deterministic preparation, trust-boundary/drift tests and two exact-command
compiler red/green probes. Full linked/native/runtime/compiled SBOM, all advisory
and independent release gates remain. No requirement or retained feature closes
on source preparation alone.

[Checkpoint84](84-ubuntu-compiler-remediation.md) extends MG-064/065/107, ADR-0020
and R-029 with frozen Ubuntu inputs, native/failure controls, real libxml2 identity
and header/control archive facts. Eight selected HIGH/all 261 SBOM findings and
independent disposition remain. No ordinary source/runtime/embedded work or
retained feature is removed, and no release promotion is accepted.

[Checkpoint83](83-locked-zeek-build.md) extends MG-064/065/107, ADR-0020 and R-029
with a pinned plain compiler, 136 authenticated archives/213 installed versions,
offline C11/C++20/native hardening and checksum/NDEBUG rejection. This verifies
the build foundation only; complete source/runtime/embedded assessment,
release gates and all retained features remain required. Actual compiler scan
fails 172 HIGH/one CRITICAL with all 640 SBOM findings retained; compiler promotion
is rejected pending component remediation and complete assessment.

[Checkpoint82](82-util-linux-runtime-assessment.md) extends MG-030/060/064/065/
107, TH-013 and R-029 with exact upstream backports on distribution source,
native descriptor red/green, CLI/ELF/normal package preservation and fresh
installed-provenance correction. Strict metadata remains; all 13 findings/four
cross-vendor HIGH CVEs and embedded/recipe/release limits are retained. No
namespace/exploit action, active promotion or feature-scope reduction occurs.

[Checkpoint81](81-embedded-sqlite-candidate.md) extends MG-030/060/064/065/107,
TH-013 and R-029 with exact publisher SQLite source, fatal C compilation in
both embedded copies, preserved 273 prior exports, native SQL/WAL controls and
real core extension-omission red/green evidence. Strict metadata parity passes;
all 13 SBOM findings/four cross-vendor HIGH CVEs and embedded/recipe/release
gaps remain. Active pins, capture/provider boundaries and full scope are retained.

[Checkpoint80](80-cares-source-remediation.md) extends MG-030/060/064/065/107,
TH-013 and R-029 with317 pinned compiler/license/API text files, an equivalent
IPv6 key guard, fatal-warning build,308 preserved exports and native/packaged
controls. Four header replays/three startup negatives retain original binaries/
analyzers. Same-DB scans preserve13 findings/four cross-vendor HIGH CVEs and
explicit release/pin inactivity; no payload/namespace exploit action is executed.

[Checkpoint79](79-current-acceptance-refresh.md) extends MG-002/057/060/061/
093/094/099 and NFR-007 with a reproduced capture-choice readiness failure,
actual-response red/green controls and selected-policy preservation. Complete
1182 backend/174 browser/21 resource cases pass with original rate/latency/disk
checks;246 client/static/contracts/build/audits pass. No role/tenant/data/AI/
capture boundary changes or broader release/retained-scope claim follows.

[Checkpoint78](78-configured-local-startup.md) extends MG-002/099, R-024/026 and
ADR-0011 with a reproduced false-ready failure, explicit WEB_ORIGIN port binding,
bounded local service identity and fail-closed configuration. Real browser
auth/inventory/CSRF/sign-out and desktop/mobile Axe checks pass;
credentials/database/other listener are preserved. Product features, API schemas,
external AI and full release gates remain unchanged.

[Checkpoint77](77-libpcap-source-remediation.md) extends MG-030/060/064/065/107, TH-013
and R-029 with exact upstream compiler-text provenance, packaging-only patch, 95
preserved public exports, eight invalid-BPF checks, header-filter/ABI and
NDEBUG-negative controls, normal package replacement and strict Zeek parity.
Unsuppressed scans retain 13 findings/four cross-vendor HIGH CVEs; no runtime promotion,
boundary or release change is inferred.

[Checkpoint76](76-zeek-runtime-distribution-candidate.md) extends
MG-030/060/064/065/107, TH-013 and R-029 with actual Ubuntu runtime build, identical
Zeek/Broker/BinPAC hashes, four strict header replays, three startup negatives and
paired same-database assessment. Preserve four cross-vendor HIGH CVEs and all 13 SBOM
findings despite zero distribution-selected HIGH/CRITICAL. No product boundary, runtime
pin or release status changes.

[Checkpoint75](75-forwarder-disk-full-recovery.md) extends FR-004/005/006/014/016/
019, MG-031/035/037/093/099 and R-007/022/027. Actual bounded-tmpfs ENOSPC after
server commitment yields safe CLI halt/pending retention, no atomic residue and
exact event/batch replay/recovery. All21 resource-profile cases,75 Linux and2
native CLI regressions pass. CI retains original throughput/latency cases and
adds the explicit private spool mount; broader durability/release remain open.

[Checkpoint74](74-inflight-postgresql-recovery.md) extends FR-004/005/006/014/
016/018/019, MG-031/033/037/093/099 and R-007/022/027. Actual PG loss during
receipt insertion yields safe CLI non-success, original pending/backoff and no
partial event/receipt/job/audit/clock advance. Four native combinations pass
same-API/session retry plus existing lease/evidence/human/tenant checks;75 shared
Linux regressions pass separately. Broader disk/outage/native/release remain.

[Checkpoint73](73-postgresql-crash-recovery.md) extends FR-004/005/006/014/016/
018/019, MG-031/033/037/093/099 and R-007/022/027. Two native installed journeys
pass actual owned PG crash/restart, safe503/readiness/liveness, unchanged user
cookie/human state, automatic API/worker recovery, original replay/evidence and
foreign-tenant denials. Final75-case Linux gate covers the shared journey/helper;
new crash cases run on native Windows. Broader DB/disk/native/release remain.

[Checkpoint72](72-minimal-zeek-source-candidate.md) extends MG-030/060/064/065/107,
TH-013 and R-029 with an actual corrected source-built candidate, exact component
commits/binary hashes, four strict header replays, three startup negatives and
current same-DB scans. Generated review binds the failed54 HIGH/0 CRITICAL gate
and OS-only CycloneDX inventory. Full embedded-component assessment/SBOM, locked
recipe, warning review, payload/live/native and release gates remain open.

In-flight API recovery: [checkpoint71](71-inflight-api-recovery-and-local-handoff.md)
and test_process_recovery.py extend FR-004/005/006/014/016/018/019,
MG-031/033/035/037/091/093/099 and R-007/022/027. Actual receipt-insert blocking,
owned API crash, PostgreSQL disconnect and rollback precede original-batch retry.
Existing real lease expiry, consequences, human disposition and tenant checks
remain. Native acceptance is 11 initial plus two corrected CLI passes; final
Linux passes 75 relevant cases. README/docs29 cover local handoff. No new complete
backend/browser/capacity/release or full-feature acceptance is inferred.

API/worker process recovery: [checkpoint70](70-api-worker-process-recovery.md)
and test_process_recovery.py extend FR-004/005/006/014/016/018/019, MG-031/033/
035/037/091/093/094 and R-007/022/027. Initial installed-process NET-001/NET-003
journeys verify API/session/admission preservation, killed committed lease,
unexpired replacement fence, actual expiry/exact retry, original evidence,
human disposition and HTTP tenant negatives. Complete1138 Windows functional
and186 Linux recovery/worker/session/workflow cases pass;13 restored service
checks pass. Actual source/status/evidence are recorded in state. Native capture, production capacity, remote
CI and full retained release/features are separate; these risks stay open.

Forwarder CLI recovery: [checkpoint69](69-forwarder-cli-process-recovery.md)
extends MG-031/033/035/037/090/091/093, FR-004/005/006, NFR-001/003/004 and R-007.
A bounded loopback port leaves existing transport/private-state guards intact.
Normal/failure OS-process crash journeys pass after commit/before ACK, with a
competing owner, exact pending-batch recovery, restart and fresh-UID rotation.
Changed-port rejection occurs before a connection. All71 relevant cases pass
on native Windows and local Linux; source/package/secret/doctor checks pass.
R-007 stays open for remaining system-level lifecycle evidence. No native capture, API/worker
process-crash, image/release or full-feature acceptance is implied.

Combined TCP scenario work: [checkpoint68](68-combined-tcp-scenarios.md),
metadata-v1-baseline-change and test_forwarder_tcp.py extend SCN-005/007/009/010,
MG-031/033/035/037/040/044/055/091/093, TH-003/005/006 and ADRs0016/0026/0029.
Focused malformed/oversized journeys prove original/new policy references,
quarantine without false event/completion, repaired/replayed identity/fingerprint
preservation, receipt finalization, exact visibility threshold and human-status
preservation on recovery. Full1130 functional and separate19 catalogue/capacity
cases pass, plus native51-table/514-row/private-bundle startup preservation and
authenticated12-input catalogue read. OS-process/CLI/native-capture/release and
retained feature gates remain. No app/schema/provider/capture boundary changes.

Zeek security candidate: [checkpoint67](67-zeek-security-update-candidate.md),
zeek-security.Dockerfile and generated security-candidate-review.json extend
MG-060/064/065/107, TH-013 and R-029. Exact five updates preserve native9.0.1/
158 packages and strict header/analyzer/startup/replay behavior. Same-DB paired
193 versus160 HIGH/CRITICAL findings,33 removed/zero new, and CycloneDX1.7/159
components have actual digest-bound evidence. Both gates remain failed (8/5
critical); no activation, waiver, payload probe, publication or release.

Loopback fixture forwarding: [checkpoint66](66-loopback-forwarder-scenarios.md)
and test_forwarder_tcp.py extend MG-031/033/035/037/091/093 and SCN-001/002/003/
004/006/007. Real TCP registration/heartbeat/ingest/completion and continuous
worker flow retain exact event/evaluation/match/group/completion identities,
fingerprints, finalization receipts and tenant audit chains through durable
instance restart and fresh-UID rotation. Authenticated TCP reads expose only
approved metadata/evidence; foreign tenant remains empty. Actual verification
is recorded in state. No native packet/capture, process-crash, capacity or release
claim follows; retained full-scope/external gates remain required.

Worker capacity/locking: [checkpoint65](65-synthetic-pipeline-capacity.md),
ADR-0036 and real PostgreSQL/auth/audit/monitoring tests extend MG-031/091/093/099,
FR-018/019 and NFR-002/004/005/006/008/012. Exact1000-record keys/evidence,
3000 evaluations, reverse replay/finalization/audit and unchanged rate/latency
targets pass in four ready Linux runs. Full1122 functional/172 browser and native
51-table preservation pass. Actual contention/deletion, positive/temporal hint
rejection, missing head, catalogue rollback and authority fences are covered.
This finite profile does not qualify native TCP/capture, saturation, cold start,
remote CI or production; all full-scope/external gates remain in the roadmap.

Worker polling: [checkpoint64](64-worker-queue-polling.md), ADR-0024,
`test_detection_worker.py` and `test_safe_test_diagnostics.py` extend
MG-091/093/099 and NFR-002/004/005/006/008. Real PostgreSQL checks reproduce the
empty-poll transaction count and prove the rotated scan's committed lease is
visible before consequences, with existing expiry/concurrency/window/sensor
coverage retained. Safe repr regression hides ephemeral password/hash fields.
Actual complete gates belong in state;1000-record and capacity acceptance remain.

Local recovery: [checkpoint63](63-local-backup-and-restore.md), MG-067/NFR-009,
records actual read-only exported snapshot, private DPAPI archive, all-table
counts/digests, malformed restore rollback, model/audit/three-role API checks
and exact owned-clone cleanup. The local P0 rehearsal has evidence; managed/
off-host backup, key recovery and agreed MG-067/103 RPO/RTO remain required.

Session availability: [checkpoint62](62-mutation-authorization-deadlines.md),
ADR-0012/0034, `test_mutation_authorization_deadlines.py`, `session.test.mts`
and `session-visibility.spec.ts` extend FR-017/018/019 and
NFR-002/004/005/006/007/012. Two real mutations across three held authorization
rows preserve session/domain/audit on deadline failure. Client and desktop/mobile
cases cover queued restoration, missing resume signals and pending remote auth;
no automatic mutation retry is introduced. Full1109 backend/172 application
journeys and native evidence are recorded in state. Remaining release and full
retained scope stay open.

Settings UI/shared context: [checkpoint61](61-workspace-settings-ui.md), ADR-0035,
`workspace-settings-intent.ts`, `workspace-settings.tsx`,
`workspace-settings.test.mts` and `settings.spec.ts` extend FR-017/018/019/020
and NFR-003/004/005/006/007/012. Closed immutable intents, current tenant/actor/
epoch, exact inherited/configured/no-op/max semantics and independent full/
minimal readbacks fence success. Real role denial, concurrent edits, committed
response loss, corrupt acknowledgement/readback, failed fresh reads/context,
foreign settings and late cross-tab clearing exercise the application. Plain
isolated labels, keyboard consent/focus, Axe and viewport checks follow the light
reference. Actual gate results belong in state; all retained release gates remain.

Workspace settings dependency: [checkpoint60](60-workspace-settings-contract.md),
ADR-0035, `test_workspace_settings.py`, `test_workspace_constraints.py`,
`test_workspace_contracts.py` and all-operation wire validation extend
FR-018/019/020 and NFR-002/003/004/005/006/010/012. Real PostgreSQL exercises
current authority, minimal versus admin projection, cross-tenant scope, strict
closed inputs/body bounds, shared budgets, concurrent first creation/updates,
no-op/stale/max versions and audit/commit rollback. Prior-schema upgrade preserves
actual synthetic seed/source/rule/evidence/audit snapshots without invented
approval backfill. Actual results are recorded in state; dependent Settings UI,
retained runtime configuration and all existing external/release gates remain.

Audit review UI: [checkpoint 59](59-audit-workspace.md), ADR-0034,
`audit-read.ts`, `audit.tsx`, `audit.test.mts` and `audit.spec.ts` extend
FR-018/019/020 and NFR-003/004/005/006/007/012. Scope/selection/order/filter and
verification coherence are checked before caching. Actual signed paging,
filters, current details, explicit verified/incomplete checks, role denials,
failed refresh and cross-tab late-response clearing use the real application.
Schema-valid corrupted responses test UI guards; real database corruption and
all three wire variants remain in the PostgreSQL checkpoint. Focus, Axe and
viewport checks retain the light Hugeicons reference. Actual results are in
state; settings, larger verification/anchoring and retained release gates remain.

Audit HTTP dependencies: [checkpoint 58](58-audit-read-and-verification-api.md),
ADR-0034, `test_audit_api.py`, `test_audit_boundaries.py`, `test_audit_contracts.py`,
`test_browser_wire_contracts.py` and client transport cases extend FR-018/019/020
and NFR-003/004/005/006/010/012. Real HTTP/PostgreSQL checks cover admin/current
session, foreign IDs/filters/cursors, exact sequence text, paging under appends,
redacted projections, modified/gapped/mismatched history, incomplete limits,
read-only behavior, shared/rate/deadline boundaries and concurrent head locks.
Consistent privileged rewrite is explicitly only local assurance. A missing
head retains unavailable authentication. Read deadlines precede authorization
locks; complete existing auth/browser regression is required. Final actual
results are in state; real audit UI and all retained work remain.

User administration: [checkpoint57](57-user-administration-workspace.md),
ADR-0033, `user.test.mts`, `users.spec.ts` and retained auth API/boundary cases
extend FR-017/018/019/020 and NFR-002/003/004/005/006/007/012. Typed one-submit
intents, explicit roles, full access review, exact owned acknowledgements, self-
authority revalidation, no-op versions and scoped revocation responses preserve
current backend rules. Passwords never appear in review/readback/storage/logs.
Meaningful negative coverage includes permissions, wrong account, lost response,
competing version, failed read and session clearing. Actual final results belong
in state. Audit list/verification and persistent settings APIs/UI remain required;
there is no claim that the core audit verifier supplies an HTTP endpoint.

Sensor administration: [checkpoint56](56-sensor-administration-workspace.md),
ADR-0032, `sensor.test.mts`, `sensors.spec.ts` and retained sensor API/constraint/
proof regressions cover FR-002/003/004/017/018/019/020 and NFR-002/003/004/005/006/
007/012. Scope/mode/interface remain immutable declarations; reviewed names and
credential changes use current versions. One-time delivery stays out of caches,
storage, URLs and logs; exact current owned metadata and session authority fence
its display. Unknown writes require review without retry; old credentials fail
actual machine requests after rotation/revoke. Contact lineage and original
identity remain separate from coverage. Finite actual gate evidence belongs in
state; remaining user/audit/settings and full release acceptance remain open.

Static identity administration: [checkpoint 55](55-static-identity-administration.md),
ADR-0031, `test_mapping_record_time.py`, expanded inventory/wire contracts,
`identity.test.mts` and `identity.spec.ts` extend FR-001/008/014/017/018/019/020
and NFR-002/003/004/005/006/007/012. Immediate approvals use exact server record
time; explicit scheduling, rollback, current authority, stable binding and
historical attribution remain. Typed drafts require confidence and full human
review; failed reads, concurrent approval, lost/mismatched acknowledgement and
session changes cannot silently create/retry replacement configuration. Capture
documentation establishes no measured coverage. Actual gate results are in state;
sensor credentials, remaining administration and complete release remain open.

Baseline approval UI: [checkpoint 54](54-baseline-approval-workspace.md),
`baseline.test.mts`, `baselines.spec.ts` and the existing 42 PG baseline API/
history/constraint cases extend FR-009/014/018/019/020 and NFR-003/004/005/006/007/
012. Checks cover latest-published versus currently-effective policy, full draft
review, immutable snapshots, empty-active/retirement, exact ports/scope/times,
original evidence preservation, owner/annotation references, permissions,
conflict/lost response/no retry, fresh scope/archive reads and scoped initial
acknowledgement confirmation. Final gate counts belong in state; no full sprint,
release or remaining administrative feature is closed by this UI increment.

Actual analyst workspace: [checkpoint 53](53-analyst-workspace.md),
`analyst.spec.ts`, retained `inventory.spec.ts`, `workflow.test.mts` and owned
`test_app_scenarios.py` extend FR-001/008/013/014/015/016/017/019/020 and
NFR-003/004/005/006/007/012. Evidence covers real overview/peers/exact event ports,
original rule witnesses and related typed cases, full human/manual workflow,
safe immutable text, identical post-commit retry, concurrent-version review,
role/deactivation/cross-tab revocation, failed reads/late replies, light desktop/
mobile layout and keyboard/Axe checks. Boundary tests reject unowned fixture
targets and forbid unrelated credential/environment reads. Final gate results
are recorded in state; remaining administration and release features stay open.

Verified monitoring read dependencies:
[checkpoint 52](52-monitoring-read-dependencies.md), ADR-0030, index-only
migration 0017, `test_monitoring_reads.py`, `test_monitoring_contracts.py`, exact
catalogue/predicate tests and real wire/client cases extend FR-001/008/015/017/019
and NFR-002/003/004/006. Evidence covers selected exact counts and unknown times,
contact-clock parity, original peer/segment/confidence grouping, port drilldown,
actual typed reverse membership, current role/tenant/parent/cursor fences,
concurrent inventory read consistency and safe SQL deadline/rate handling.
All 55 browser operations have actual wire samples. Current browser/source/
native evidence is in state; full mandatory-PG regression passes 931 cases
(562 PG / 369 non-PG). The checkpoint uses an explicit staged-byte proof and
commit; complete analyst UI and all retained release/features remain required.

Human investigations: [checkpoint 51](51-human-investigation-workflow.md),
ADR-0029, migration 0016, `test_investigation_workflow.py`,
`test_workflow_contracts.py` and expanded actual wire/client tests extend
FR-014/015/016/018/019 and NFR-003/004/006/012: typed real parent/actor/audit
FKs, manual create/attach, immutable notes/history, selected assignment,
reasoned status/explicit reopen, strict versions, identical/changed retries,
actual post-commit response loss, concurrency and transactional failure
injection. Equal typed UUIDs, tenant/role/CSRF/foreign references, corrupted
history/children, Unicode/size/page/rate/clock limits and preserved automatic
disposition are covered. All 52 browser operations have actual PostgreSQL wire
samples. Final full regression/browser/security/native evidence is recorded in
the state ledger; full real analyst screens and all release/retained acceptance
remain required. No whole-sprint completion is inferred.

Typed investigation reads: [checkpoint 50](50-typed-investigation-read-api.md),
`test_investigation_reads.py`, `test_investigation_contracts.py`, expanded real
wire/client cases and migration 0015 extend FR-013/014/015/019 and NFR-003/004/006:
all-role selected summaries, current authority/tenant/typed-ID collision tests,
original network/sensor/NET-003 evidence and safe corruption failures, exact
sequences, bounded filters/cursors/rates/deadlines and native preservation/HTTP.
Full human/manual workflow, real analyst screens and retained release acceptance
remain required; final regression/browser evidence is in the state ledger.

AI credential boundary: [checkpoint 49](49-ai-credential-boundary.md) and
`test_ai_configuration.py` add prerequisite FR-021 / NFR-003/004 evidence:
unreviewed enablement rejected through constructor/environment/dotenv in all
four environments, valid AI-off settings, ignored synthetic provider keys,
safe errors/serialization and core startup without an OpenAI import. No
existing provider credential is accessed. MG-070–075 and full AI acceptance
remain open; no provider egress/claim-validation completion is asserted.

Normalized metadata: [checkpoint 48](48-normalized-event-read-api.md),
`test_event_reads.py`, `test_pagination.py`, expanded browser wire/client cases
and migration 0014 extend FR-007/008/014/015/019 and NFR-002/003/004/006 with
analyst-only tenant reads, exact strings/clocks, historical candidates, bounded
queries/cursors/rates, role/session negatives and native preservation. Full
alert/incident/manual workflow, UI and release acceptance remain open.


SYS-001: [checkpoint 47](47-durable-sensor-visibility.md),
`test_sensor_gaps.py`, `test_worker_cli.py` and historical foundation tests extend
FR-006/007/013/014/018/019/020 and NFR-002/003/004/010/012 with exact grace/threshold,
durable timer/receipt history, downtime/order/race/clock/lease/rollback negatives,
composite tenant/fact FKs, preserved human resolution and migration preservation.
Native HTTP recovery uses a real continuous local worker. Future resource/role/
workflow/browser, complete scenario/capacity and release acceptance remain open.


Update as implementation lands.

NET-003: [checkpoint 46](46-net003-event-time-windows.md), `test_window_clock.py`,
`test_failure_windows.py` and catalog/legacy upgrade tests extend
FR-006/007/008/009/012/014/018/019/020 and NFR-002/003/004/010/012 with fixed
admission, source-clock isolation, exact thresholds/ties/edges, late promotion,
positive witness history, dependency-safe finalization and real native replay.
Includes tenant/source/FK, concurrency/corruption/rollback and non-destructive
legacy coverage. These nine reviewed metadata inputs do not close SYS-001,
complete native/scenario/API/UI/capacity or release acceptance.

Durable network evaluation: [checkpoint 45](45-durable-network-evaluation.md),
`test_detection_rules.py`, `test_detection_worker.py` and `test_worker_cli.py`
extend FR-006/008/009/010/011/014/018/019 and NFR-003/004/010/012. Evidence covers
original policy predicates, explicit gaps, unique positive-only matches, bounded
grouping, preserved human disposition, fenced claims/expiry/retry, atomic audit/
commit failure and tenant/parent/upgrade negatives. Generic dispatch is not
evaluation coverage. NET-003/SYS-001, complete scenario/role/API/UI, capacity and
release acceptance remain open.

Reviewed forwarder: [checkpoint 44](44-reviewed-forwarder.md), `test_forwarder.py`
and the reader/transport/store tests extend FR-004/006/007/019/020 and
NFR-002/003/004/010 with reviewed metadata-only forwarding, durable pending IDs,
contiguous checkpoint/quarantine, strict receipt verification, restart/rotation/
response-loss/413/429/auth/disk handling, explicit fixture contact and isolated
wheel resources/dependencies. Shared DTOs preserve the frozen API. Hardware
power-loss, native/live lifecycle, worker/rules, throughput/recovery and release
acceptance remain open; one-record replay is not capacity evidence.

Finite-source completion: [checkpoint 43](43-source-completion-watermarks.md) and
`test_source_completion.py` extend FR-004/006/007/018/019/020 and
NFR-002/003/004/012 with server-derived all-record completion, immutable final
fixture watermarks, original clock-quality preservation and atomic receipt/job/
audit. Tests cover incomplete/closed-source behavior, ownership/count/interval/
credential/job bindings, rotation/revocation/races, response loss, post-write
rollback, clock guards, catalog withdrawal and non-destructive prior-job backfill.
This is not completed evaluation, a live clock policy, or forwarder acceptance.

Durable metadata acceptance: [checkpoint 42](42-durable-metadata-ingestion.md),
`test_record_digest.py`, `test_ingestion.py` and `test_event_snapshots.py` extend
FR-004/006/007/008/009/018/019/020 and NFR-002/003/004/012 with credential-owned
reviewed input, exact complete-facts deduplication, indexed receipts, atomic
events/jobs/audit, original-time configuration snapshots and composite owner/parent
constraints. Includes response loss, transaction rollback, concurrency/revocation,
rotation, malformed/body/batch bounds and prior-schema preservation. Pending jobs
are not rule results; completion/forwarder/detection/workflow/release stay open.

MG-030/031 partial evidence: [Zeek checkpoint](41-zeek-header-verification.md) covers exact runtime pin, enumerated disable/allow operations, no-content/reassembly guards, native JSON contract fixtures, header-only IPv4/IPv6/VLAN transport cases and fresh-UID stable fingerprints (FR-004/006/007/020 and NFR-002/003/010 prerequisites). It does not prove payload-sentinel or live readiness, ingestion or alert correctness. The rejected payload probe and failed image scan (MG-107/R-029) remain explicit gates. Secret-checksum exclusions are exact-path/field rules with negative tests.

Source identity evidence: [checkpoint](40-reviewed-source-sessions.md), `test_fixture_catalog.py`, `test_source_contract.py`, `test_source_sessions.py` and `test_source_constraints.py` extend FR-004/019 credential-derived ownership, FR-006 retry prerequisites, FR-007 synthetic/source-vs-registration time separation, FR-020 reviewed synthetic provenance, NFR-002 bounds/strict version, NFR-003 metadata-only catalog, NFR-004 safe errors and FR-018/NFR-012 atomic source/audit behavior. Includes actual post-commit response loss, concurrency, rotation/revocation, foreign/same-sensor composite FKs, prior seed-preserving upgrade and installed-wheel resources. Event/alert idempotency and full ingestion/detection/privacy/release acceptance remain open.

Live browser increment: [checkpoint](39-live-inventory-workspace.md) supplies current FR-001/008/009/017/018/019/020 and NFR-002/004/005/006/007 evidence: real authenticated inventory/configuration/contact reads; role-aware audited CRUD/archive; epoch-scoped query clearing, revocation and cross-tab logout; immutable history display; explicit coverage gaps; conflict/unknown-outcome reconciliation; safe text and tested desktop/mobile keyboard/Axe states. `tests/app/inventory.spec.ts` uses a real isolated API/PostgreSQL lab except explicitly labelled failure/empty response mocks. `tests/client/session.test.mts` adds seven controller negatives. Server tenant/business enforcement still comes from the unchanged PostgreSQL suite; complete workflow/release and retained features remain pending.

## Complete requirement coverage after repository audit

Status at audit: every row is planned/unimplemented. Evidence must be linked here as work lands; a mockup or scaffold smoke test does not satisfy application acceptance. ADR-0009/0010/0011 refine the existing contracts without removing requirements.

Current partial evidence: [environment](29-environment-verification.md) verifies local boot/configuration/tooling and source/dependency scans; [UI review](30-ui-reference-review.md) verifies prototype interactions, safe text rendering and tested accessibility states. Full FR/NFR acceptance remains pending the real application. In particular, bootstrap DB connectivity is not migration/tenant isolation evidence, and viewer preview is not server authorization.

MG-010 contract evidence: `packages/contracts/tests/test_network.py` verifies source/receive time precision (FR-007), synthetic provenance (FR-020), allowlist and bounded safe parsing (NFR-002/003), and pure fingerprint scoping/replay prerequisites (FR-006). These are 32 passing contract tests; persisted ingestion, HTTP request bounds and credential-derived source ownership remain later acceptance gates.

Database foundation evidence: `tests/integration/test_foundation.py` and `test_schema_health.py` pass 14 real PostgreSQL tests for current-schema upgrades/drift, tenant reads/composite actor FK (FR-019), atomic provisioning/audit rollback (FR-018), serialized append/corruption detection/bounds (NFR-012), guarded downgrade and schema-aware safe readiness. Coverage is limited to current tenant/user/audit primitives, not all future resources or auth endpoints. Internal provisioning uses an already-hashed credential; modern password/session behavior still requires MG-020/021 tests.

Authentication evidence: [checkpoint record](33-authentication-and-access.md) records 117 passing tests, including 58 PostgreSQL tests. `test_auth_api.py` and `test_auth_boundaries.py` verify FR-018 atomic user/session/audit behavior including failed commit; FR-019 current-resource tenant/FK/role checks; NFR-002 request bounds; NFR-004 safe errors/hash-only persistence; NFR-005 Argon2id/legacy rehash/session lifecycle/cookie/Origin/CSRF; NFR-006 bounded user pages/shared budgets; NFR-012 existing chain preservation across migration. Unit tests verify proof tampering, password work caps and configuration privacy. This supersedes the foundation's pending MG-020 server work; browser login, other resources, deployment and release acceptance remain pending.

Inventory evidence: [checkpoint](34-inventory-and-static-identity.md), `test_inventory_contracts.py`, `test_inventory_api.py`, `test_inventory_constraints.py`, `test_static_identity.py` and extended `test_foundation.py` cover FR-001 current server inventory/archive; FR-008 exact source-time/segment identity and unknown/ambiguity/history; FR-018 sensitive writes/commit failure; FR-019 current endpoint/parent FK/role/cursor scope; NFR-002/004/006 typed bounded requests/safe errors/pages; NFR-012 preserved audit across upgrade and atomic mutations. Real browser inventory, sensor/ingestion attribution and detection acceptance remain pending.

Sensor evidence: [checkpoint](35-sensor-credentials-and-heartbeat.md), `test_sensor_contracts_proofs.py`, `test_sensor_api.py`, `test_sensor_constraints.py` and extended migration tests cover FR-002 one-time hash-only credentials; FR-003 server contact/time/clock/retry behavior; FR-004 heartbeat credential-derived identity and spoof rejection (Zeek/source-session ownership pending); FR-017 contact/capture caveat summaries (real UI pending); FR-018 token/admin/audit commit atomicity; FR-019 current endpoints and parent/same-sensor FKs; NFR-002/004/006 strict bounds, no secret leakage and shared limits. Durable gap alerts, ingestion, capture verification and release acceptance remain pending.

Initial seed evidence: [checkpoint](36-demo-seed.md), `test_demo_files_contracts.py`, `test_demo_seed.py` and prior-schema tests verify FR-001/008/020 stable fictional profiles/mappings; FR-002 generated sensor credential and hash-only persistence; FR-018 atomic provisioning/audit; FR-019 scoped resources/other-tenant preservation; NFR-001 repeat/concurrent/failed-commit bootstrap; NFR-004 private delivery, redaction and local-only target gates. Later baseline/event/alert/incident seed phases, real UI and full scenario/release evidence remain pending.

Baseline evidence: [checkpoint](37-baseline-publication.md), `test_baseline_contracts.py`, `test_baseline_api.py`, `test_baseline_history.py`, `test_baseline_constraints.py` and extended seed/foundation tests cover FR-009 immutable approved configuration/history; FR-018 publish/retire/audit atomicity; FR-019 current endpoint/nested/FK/role scope; FR-020 explicit fictional initial policies; NFR-001 guarded repeatable data phase; NFR-002/004/006 bounded typed snapshots/pages, safe errors and shared limits; NFR-012 preserved prior seed/audit across migration. Historical revision selection is groundwork for FR-014; persisted event/evaluation references, actual rules, observed peers and baseline approval UI remain pending.

Generated client evidence: [checkpoint](38-browser-contract-and-client.md) covers NFR-001 deterministic environment-free schema/static/runtime generation and drift gates; NFR-002/004/006 bounded typed requests/decoded responses, safe numbers/errors and fixed operation paths; NFR-005 cookie/CSRF/session-generation transport; FR-018 explicit uncertain mutation outcome without automatic replay; FR-019 exclusion of machine authority and continued server role/tenant enforcement. 41 client tests, compiled type negatives, four native-browser transport tests and a PostgreSQL-to-JavaScript check of all 33 browser operations/66 wire samples support this scope, alongside the full existing API suite. Real UI authorization/query invalidation and deployment/release acceptance remain pending.

| Requirement | Issues / checkpoint | Required verification |
|---|---|---|
| FR-001 | MG-022/051/094; CP5/8 | Admin CRUD/archive, validation, RBAC and tenant negatives |
| FR-002 | MG-024/025; CP5 | One-time token/no-store, hash-only persistence and redaction |
| FR-003 | MG-026/037; CP5/6 | Credential-derived server heartbeat and time boundary |
| FR-004 | MG-033/090; CP6 | Body spoof/source-session foreign-owner rejection |
| FR-005 | MG-031/032/036; CP6 | JSONL-to-DB, partial lines/rotation/outage/disk full |
| FR-006 | MG-035/090/091; CP6/7 | Lost response, duplicate/fresh replay, worker crash/concurrency |
| FR-007 | MG-034/092; CP6 | Decimal source precision, UTC/receive separation, skew |
| FR-008 | MG-023/092; CP5/7 | Segment/time-bound static, zero/multiple mappings |
| FR-009 | MG-040/055; CP7/8 | Rationale, immutable version/effective time and concurrency |
| FR-010 | MG-041; CP7 | NET-001 positive/negative/config-gap/history tests |
| FR-011 | MG-042; CP7 | NET-002 port/transport, nullable service and near miss |
| FR-012 | MG-043/092; CP7 | Threshold/window/late/duplicate/order boundaries |
| FR-013 | MG-044; CP7 | Enrollment/stale/recovery/new episode; telemetry-gap copy |
| FR-014 | MG-045/047; CP7 | Rule version and immutable evidence/config references |
| FR-015 | MG-053/054; CP8 | Bounded filters/list/detail, roles/tenant, browser flow |
| FR-016 | MG-054/094; CP8 | Human reason/note/status/reopen, immutable audited history |
| FR-017 | MG-050–052; CP8 | Capture/identity/heartbeat and stale/unknown/empty states |
| FR-018 | MG-062/094; CP5/8 | Sensitive mutation + audit transaction; concurrent chain |
| FR-019 | MG-013/021; CP5 onward | Every resource read/write/nested FK/cursor/job tenant negative |
| FR-020 | MG-014/031/096; CP4/6 | Reviewed fictional fixtures and visible synthetic banner |
| FR-021 | MG-070–075; CP10 | Allowlist, claim validator, injection/provider failure/AI off |
| FR-022 | MG-080/081; CP10 gated; passive identity synthetic slice ([c012](c012-passive-identity.md), ADR-0048: bindings, precedence, ID-001, ID-002); synthetic fixtures implemented ([c007](c010-dns-enrichment.md), ADR-0047) | Enrichment preserves existing event identity (conn id/fingerprint regression test); privacy/boundary approval limited to synthetic reserved-name fixtures; Zeek DNS analyzer stays gated |
| FR-023 | MG-082; CP10 | Formula/CSV escaping, size/auth/tenant/rate limit |
| NFR-001 | MG-002–005; CP3/9 | Locked new-machine installation, doctor and repeated clean setup |
| NFR-002 | MG-033/061; CP6/9 | Pre-parse body/batch/line bounds incl chunked; malformed/auth negatives |
| NFR-003 | MG-030/063/070; CP6/10 | Analyzer policy, allowlist, no raw row/DLQ/log/AI payload |
| NFR-004 | MG-005/063/064; CP3/9 | Secret scanner, redaction and credential tests |
| NFR-005 | MG-020/021; CP5 | Adaptive password hash, session rotation/expiry/revoke, cookie/CSRF |
| NFR-006 | MG-061/094; CP8/9 | Maximum page/batch/export, stable cursor and RBAC |
| NFR-007 | MG-057/096; CP4/8 | Keyboard/focus, semantic labels, contrast and edge states |
| NFR-008 | MG-093/099; CP9/10 | Hardware/dataset/version p50/p95 and >=20/s, <=5s post-commit |
| NFR-009 | MG-067; CP9/10 | Disposable DB backup/restore rehearsal with recovery evidence |
| NFR-010 | MG-002/030/064/065; CP3/9 | Exact pins/locks, frozen install, tested image digest/SBOM |
| NFR-011 | MG-066; CP10 | Entity policy, evidence pinning, deletion verification/audit epochs |
| NFR-012 | MG-062; CP5/9 | Canonical chain, concurrent append, alteration/missing entry and limitation |

| Requirement/risk | Implementation area | Verification | Documentation |
|---|---|---|---|
| FR-002, FR-004, TH-001 | Sensor auth/ingestion | Spoofed sensor ID, revoked token, body ID tampering | `06-data-contracts`, `08-sensor-zeek`, `10-security-threat-model` |
| FR-006, R-007 | Ingestion fingerprint | Duplicate batch/replay | `06-data-contracts`, `15-test-strategy` |
| FR-008, R-002 | Identity resolver | Static, unknown, ambiguous IP | `06-data-contracts`, `07-detection-and-correlation` |
| FR-010–FR-013 | Detection engine | SCN-001–SCN-005 + near misses | `07-detection-and-correlation`, `09-simulator-scenarios` |
| FR-016, FR-018, TH-006 | Incident/audit | Unauthorized status change; chain verification | `06-data-contracts`, `10-security-threat-model` |
| FR-019, TH-005 | Tenancy layer | Cross-tenant read/write | `04-architecture`, `10-security-threat-model` |
| NFR-003, R-003 | Data minimization | Schema/log and fixture review | `11-privacy-data-classification` |
| FR-017, R-001 | Sensor coverage UI | Stale/no traffic/limited capture | `08-sensor-zeek`, `18-ui-design` |
| FR-021, TH-009/010 | AI evidence service | Injection, hallucination, egress/fail-closed | `13-ai-safety` |
| NFR-001, R-012 | Dev environment | Clean clone setup | `05-environment-setup` |
| NFR-010, NFR-012 | CI/supply chain/audit | Lockfile, SBOM, scan and hash checks | `16-operations-observability`, `17-deployment-and-release` |


MG-083 local adapter evidence: [checkpoint105](105-ocsf-ecs-integration.md),
[ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md) and
[exact mappings](parallel/mg-083-adapter.md) extend FR-007/019/020 and
NFR-003/004/006/010. Tests cover source/receive UTC microseconds, full supported
range, exact int64 counters/decimal durations, null/zero/unknown distinctions,
source-context mismatches, invalid copied models, synthetic catalog provenance,
strict field allowlists, closed unknowns and atomic output bounds. Primary853
functional cases pass;114 pass from the extracted source archive using actual
installed wheels and Python-I, with root test setup excluded and adapter path/hash
verified. Official OCSF complete JSON Schema and ECS complete flat definitions are
hash-pinned/offline; ECS field validation is not an event-level JSON Schema or
standards certification. No new endpoint or object authorization is claimed;
trusted context remains the future authorized caller's responsibility. MG-084
requires its own scoped consumer/auth/audit/delivery and destination acceptance.
