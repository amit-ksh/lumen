# 21 - Sprint Plan (No Calendar Dates)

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
fixture-only SIEM sender with132 sender/adapter and1014 complete non-PostgreSQL
regression passes, exact CI156-source typing and unchanged application contracts.
Real approved local receiver/key/delivery/image qualification and general SIEM
application export remain required; no full sprint/release acceptance follows.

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

[Checkpoint96](96-selected-metadata-csv-ui.md) completes local Sprint 8 FR-023/
MG-082 selected CSV UI acceptance with 276 client and 200 native application cases,
zero retries, accessible light Hugeicons controls and actual file/audit evidence.
MG-097 saved filters/richer notes and every other retained feature remain. No
whole sprint, CP9/CP10 or application goal closes; release gates are unchanged.

[Checkpoint95](95-selected-metadata-csv-api.md) develops Sprint 8 FR-023/MG-082
CSV preparation: bounded tenant selections, literal-text files and minimized
transactional audit. All 1,317 selected functional cases pass across the recorded segments. Browser
selection/download, saved filters/notes, every other retained feature and Sprint 6
release gates remain; no whole sprint closes from the server increment.

[Checkpoint94](94-reviewed-runtime-input-sbom.md) advances Sprint 6 MG-107/064/065 with a maintained
SBOM enrichment command and actual schema/image/input controls. All 93 related
cases pass. The artifact retains 12 findings and incomplete composition; no
whole sprint or retained feature tier closes.

[Checkpoint93](93-generated-input-component-catalog.md) advances Sprint 6 MG-107/064/065 with actual ownership
for 1,042 generated inputs and 21 source/11 vendored catalog groups. All 79 related
cases pass. Full transitive SBOM/advisories, retention and independent/fresh-machine
release work remain; no whole sprint or retained feature tier closes.

[Checkpoint92](92-compiler-header-attribution.md) advances Sprint 6 MG-107/064/065 with verified compiler
header provenance. All 75 related cases pass; complete generated/vendored component
attribution, embedded SBOM/advisories, retention and independent/fresh-machine
release work remain. No whole sprint or retained feature tier closes.

[Checkpoint91](91-compile-input-provenance-and-retention.md) advances Sprint 6
MG-107/064/065 with maintained compile-input evidence and local image retention.
Full component/version attribution, all advisory dispositions, retained source/
package inputs, fresh-machine/managed recovery and independent release remain.
No whole sprint or retained feature tier closes.

[Checkpoint90](90-locked-runtime-packaging.md) advances Sprint 6 MG-107/064/065
with maintained locked runtime packaging, fresh native/header parity and scans.
The full SBOM retains 12 findings/two HIGH-rated IDs; compiled embedded inventory,
advisory/retention/independent release and all retained features remain. No whole
sprint or priority tier closes from this scoped increment.

Sprint3/6 dependency progress: [checkpoint88](88-binpac-literal-bounds.md) fixes
the reproduced BinPAC source compile failure and verifies representative valid/
malformed literal cases in release/ASan execution. Full source/runtime/compiled
SBOM/release and all retained P1/P2 remain; no whole sprint closes.

Sprint3/6 dependency progress: [checkpoint87](87-source-repository-metadata.md)
provides checked source metadata and real configure evidence after the missing
archive metadata failure. All 51 scoped tests pass. Actual full compilation/
runtime/compiled SBOM/release and all retained P1/P2 remain; no sprint closes.

Sprint3/6 dependency progress: [checkpoint86](86-linked-source-build.md) verifies
the linked CAF regression with corrected internal paths and required metadata
initialization. Exact release/sanitizer-TU runs and NDEBUG rejection pass. Full
source/runtime/compiled SBOM/release and retained P1/P2 remain; no sprint closes.

Sprint3/6 dependency progress: [checkpoint85](85-maintained-zeek-source-build.md)
maintains 5,617 pinned source inputs and 20 checked build inputs, with deterministic
preparation and 45 passing source/compiler/profile tests. Exact-command compiler
corrections are verified; complete linked build/native/runtime/release gates and
all retained P1/P2 work remain. No whole sprint closes.

Sprint3/6 dependency progress: [checkpoint84](84-ubuntu-compiler-remediation.md)
qualifies frozen Ubuntu compiler inputs/native execution and actual libxml2
replacement. Eight selected HIGH and all 261 full-SBOM findings remain; header
payload evidence is not a waiver. Full source/runtime/embedded/release and all
retained P1/P2 commitments remain. No whole sprint closes.

Sprint3/6 dependency progress: [checkpoint83](83-locked-zeek-build.md) adds a
maintained pinned plain compiler and exact offline package graph with native
and rejection controls. Full source/runtime/embedded/release acceptance and all
P1/P2 commitments remain. Its actual compiler security gate fails 172 HIGH/one
CRITICAL, with all 640 SBOM findings retained. No whole sprint closes.

Sprint3/6 dependency progress: [checkpoint82](82-util-linux-runtime-assessment.md)
backports helper descriptor fixes with preserved distribution patches/options,
private native red/green, normal packaging, installed provenance and strict
parity. No whole sprint closes: all 13 findings/four cross-vendor HIGH CVEs and
full embedded/recipe/release/retained feature acceptance remain required.

Sprint3/6 dependency progress: [checkpoint81](81-embedded-sqlite-candidate.md)
qualifies both embedded SQLite copies with publisher-exact source, fatal C
warnings, native SQL/WAL/ABI and actual core extension-omission red/green tests.
Strict parity remains; full embedded SBOM/recipe/security/release gates and all
retained P1/P2 work stay open. No whole sprint is closed by this candidate.

Sprint3/6 dependency progress: [checkpoint80](80-cares-source-remediation.md)
qualifies source-remediated c-ares with preserved308 prior exports, compiler-
fatal warnings, native/packaged regression and unchanged strict header behavior.
The unactivated candidate retains13 SBOM findings/four cross-vendor HIGH CVEs;
full source/recipe/release and every retained feature commitment remain open.

Current local acceptance: [checkpoint79](79-current-acceptance-refresh.md)
passes1182 full backend,174 desktop/mobile browser and21 required isolated
resource cases after fixing baseline choice readiness. Original throughput/
latency and actual ENOSPC controls pass; all production limits stay unchanged.
Every retained P1/P2 and separate image/native/live/release gate remains open.

Sprint 0/2 local startup: [checkpoint78](78-configured-local-startup.md) restores
API/worker and configured web3001 while preserving the existing port3000 listener and
database. The false-ready check is corrected; actual browser/CSRF/desktop-mobile
accessibility, settings, typing and production build pass. Fresh-machine/remote CI, full
application acceptance and all retained P1/P2 remain open.

Sprint 3/6 dependency progress: [checkpoint77](77-libpcap-source-remediation.md)
verifies a pinned libpcap source fix, native safety/ABI regression and normal packaged
runtime replacement. Four Zeek header replays and three startup negatives preserve
behavior. Remaining scanner/component/build/release and full feature acceptance keep
these sprints open.

Sprint 3/6 image progress: [checkpoint76](76-zeek-runtime-distribution-candidate.md)
verifies an unactivated Ubuntu runtime with identical binaries, four header replays and
three startup negatives. The zero HIGH/CRITICAL distribution-selected scan does not
close security acceptance: four CVEs retain HIGH ratings elsewhere and 13 SBOM findings
remain. No full sprint is closed.

These are ordered engineering phases, not date-based commitments. Extend/split as needed. Do not compress quality gates to meet arbitrary time limits.

[Implementation roadmap](28-implementation-roadmap.md) supplies dependency/exit gates, missing issues and the full retained P1/P2 feature ledger. [State](implementation-state.md) records actual completion. A minimal local restore rehearsal precedes P0 release; full configurable retention/recovery remains P1. Durable evaluation and historical configuration are prerequisites for rules, not later hardening.

## Planning estimates updated 15 November 2026

The safe formatted-note increment is locally complete (100% of its checkpoint
scope). Sprint8+ enrichment/enterprise capability coverage remains approximately
20%, and full retained P0/P1/P2 coverage approximately45%. These rough feature-group
estimates are not audited acceptance percentages or time-to-completion. The core
monitoring/workflow is further along than AI, enterprise and independent release.

## Current evidence-based status (15 November 2026)

| Sprint | Status | Remaining acceptance |
|---|---|---|
| 0 - Audit/environment | Pinned local setup and restored configured API/worker/web; all13 readiness checks pass | Fresh-machine walkthrough and remote CI |
| 1 - Domain/persistence | Schema0020; tenant domains, historical evidence, receipts, preferences and note formats; checkpoint99's1,432 functional cases pass | Retained later domains and full release |
| 2 - Auth/inventory | Real session/roles, inventory/mappings, sensors and user administration covered by complete252-case native acceptance | Deployed/independent review and later-resource authorization |
| 3 - Zeek/ingestion | Reviewed fixture pipeline, real CLI/API/worker, committed/in-flight DB recovery and bounded spool ENOSPC verified | Payload authorization/image hardening; prolonged outage locally qualified in checkpoint101; broader DB-disk/host-resource/native/live qualification remains |
| 4 - Baselines/detections | NET-001/002/003 and SYS-001, historical policy/event-time evidence, real approval UI and prior measured1000-record profile | Volume/identity rules, wider scenarios and remaining native/live qualification |
| 5 - Dashboard/workflow | Light Hugeicons monitoring/administration plus CSV, private filters and safe formatted notes; all252 native cases pass | Full release and retained later interfaces |
| 6 - Hardening/release | Current309 clients/252 browsers/static/build/web audit pass; checkpoint101 eight native outage cases plus prior1,432 functional/21 resource and local encrypted-restore evidence retained | Runtime/compiler/SBOM advisories, broader resource recovery, managed/off-host/fresh-machine DR and independent release |
| 7 - AI | Planned; enablement fails closed; repository Gemini slot reserved without provider use | Evidence bundle, adapter/claim/injection/review UX; provider/data/region/retention approval before egress |
| 8+ - Enrichment/enterprise | CSV/private filters/richer notes locally verified; full remaining scope retained | Identity/DNS/volume rules, retention, adapters/enterprise/appliance and their approval gates |

These phases overlap by dependency. The table distinguishes implemented local increments from complete combined acceptance; it does not close a whole sprint from a backend checkpoint or mockup. Actual commands/commits and current work are in the [state ledger](implementation-state.md); the [roadmap](28-implementation-roadmap.md) retains all later features.

Sprint3/6 image progress: [checkpoint72](72-minimal-zeek-source-candidate.md)
builds a separate corrected minimal runtime and passes strict header parity.
Fresh same-DB scan reports54 HIGH/0 CRITICAL; the release gate still fails.
Active pins remain unchanged. No sprint is closed from this scoped assessment.

Sprint3/6 recovery progress: [checkpoint73](73-postgresql-crash-recovery.md)
passes two native installed journeys through a real owned PostgreSQL crash/
restart and75 final Linux shared-process/forwarder regressions. Safe outage
responses, automatic recovery and original human/evidence/session/tenant state
are verified. Uncommitted DB/disk/longer outage/native/live and full release
acceptance remain; this does not close an entire sprint.

Sprint3/6 in-flight recovery: [checkpoint74](74-inflight-postgresql-recovery.md)
passes four native committed/in-flight combinations and75 shared Linux
regressions. Actual CLI failure/pending retention, zero partial admission and
same-API/session retry are verified. Longer outage/disk/resource/native/live
and complete release remain; the full retained scope is unchanged.

Sprint3/6 storage progress: [checkpoint75](75-forwarder-disk-full-recovery.md)
passes two real spool-full CLI cases alongside unchanged performance targets:
21 required Linux resource cases total, plus75 Linux/2 native CLI regressions.
Pending state/event identity and all replay/audit/tenant checks survive. Broader
disk/outage/native/live and full release remain; no sprint is closed here.

## Sprint 0 - Discovery, repository audit and environment

**Goal:** establish baseline and reproducible developer environment.

Tasks: inspect repository/git status/stack/tests; identify existing work and gaps; adopt this pack and resolve conflicts via ADR; create/validate workspace, `AGENTS.md`, `.env.example`, tool pins and scripts; set up PostgreSQL Compose service and health checks; add CI lint/type/unit checks; verify clean clone setup.

**Exit:** clean developer setup starts infrastructure and runs health-checked web/API skeleton. Existing work is preserved.

## Sprint 1 - Domain model, contracts and persistence

**Goal:** stable schema and tenancy foundation.

Tasks: canonical Pydantic contracts; tenant/user/sensor/device/mapping/baseline/event/alert/incident/audit models; Alembic initial migration and deterministic seed; tenant repository helpers and cross-tenant tests; OpenAPI snapshot and frontend API client base.

**Exit:** migrations work from empty DB; demo inventory fetches; tenant-isolation tests pass.

## Sprint 2 - Authentication, authorization and inventory

**Goal:** secure analyst/admin access and usable inventory.

Tasks: login/logout/session; password hash/cookie/CSRF; admin/analyst/viewer role checks; device CRUD and static IP mapping; sensor registry/one-time token/rotate/revoke; audit login and inventory changes.

**Exit:** unauthorized requests denied; role/tenant tests pass; demo devices visible.

## Sprint 3 - Zeek integration and idempotent ingestion

**Goal:** accept Zeek metadata through replay fixtures.

Tasks: pin Zeek release and JSON `conn.log`; add version-specific fixtures; implement forwarder reader/checkpoint/batching; sensor auth and server-side identity derivation; normalization and validation; event fingerprint/unique constraint; heartbeat and forwarder diagnostics.

**Exit:** fixture → Zeek or clearly labelled fixture input → forwarder → API → DB works; duplicate replay does not duplicate events; malformed event does not crash worker.

## Sprint 4 - Baselines and deterministic detections

**Goal:** convert events into explainable alerts.

Tasks: versioned peer/service baseline; NET-001, NET-002, NET-003; SYS-001 stale sensor; severity/confidence/identity separation; rule version/evidence; alert dedup/group; scenario regression suite.

**Exit:** SCN-001 through SCN-008 pass; every alert traces to source facts; no “device compromised” overclaim.

## Sprint 5 - Analyst workflow and dashboard

**Goal:** full investigation loop.

Tasks: overview/visibility panel; device detail/observed peers/baseline; sensor health; alert list/detail/evidence; incident list/detail/notes/status; audit viewer; baseline approval; all empty/stale/error/unknown states; accessibility.

**Exit:** analyst reviews, annotates and resolves an incident with audit history; dashboard never implies complete visibility.

## Sprint 6 - Hardening, operations and release candidate

**Goal:** repeatable and safe local demo.

Tasks: input/rate limits and safe errors; dependency/secret/container scans and SBOM; audit hash-chain verification; backup/restore rehearsal; performance and repeated replay tests; security/accessibility fixes; seed/reset scripts, runbook and release notes.

**Exit:** P0 requirements pass; no unresolved P0 risk; end-to-end demo reproducible twice.

## Sprint 7 - Optional AI investigation assistant (P1)

**Goal:** evidence-grounded assistance without weakening deterministic detection.

Tasks: evidence bundle/provider abstraction; disabled-by-default feature flag; pseudonymization/minimization; structured response schema/evidence IDs; claim validation/fallback; prompt-injection and provider-failure tests; UI review/accept flow.

**Exit:** AI cannot change severity/status/configuration; unsupported facts rejected; core workflow functions with AI off.

## Sprint 8 - Optional enrichments (P1/P2)

Consider DNS after privacy review, DHCP/ARP identity, CSV export, OCSF/ECS adapter, SIEM, observability/retention and customer packaging. Each needs an ADR, requirements, privacy/security review, tests and limitations.

## Sprint governance

At start select backlog issues and verify dependencies. During sprint update status/evidence. At end demo, run acceptance suite, review risks, update docs/ADRs and explicitly defer unfinished work. Definition of Done outranks calendar pressure.
