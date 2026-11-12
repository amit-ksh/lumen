# 21 - Sprint Plan (No Calendar Dates)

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

## Current evidence-based status (12 November 2026)

| Sprint | Status | Remaining acceptance |
|---|---|---|
| 0 - Audit/environment | Local checkpoints verified | True fresh-machine walkthrough and remote CI |
| 1 - Domain/persistence | Schema0018, seed, contracts, network/sensor/manual investigation and workspace preference domains implemented; checkpoint70 passes1138 complete functional cases; separate capacity evidence remains checkpoint68 | Complete lifecycle/release acceptance; retained P1/P2 domains remain later |
| 2 - Auth/inventory | Real login/inventory/static mappings/capture/sensor credential/user administration locally verified; checkpoint65 retains the full172-journey application regression | Complete combined lifecycle/release acceptance; later resource additions retain their own authorization gates |
| 3 - Zeek/ingestion | Reviewed pipeline and sensor gap/recovery implemented; checkpoint71 verifies in-flight API rollback, original-batch retry, worker/CLI recovery and tenant/human-state preservation on native Windows and Linux | Payload authorization/image hardening, database outage and full native/live lifecycle acceptance |
| 4 - Baselines/detections | Three network rules plus durable SYS-001, historical policy, late snapshots/grouping and baseline approval UI implemented; combined TCP approval/gap/human-recovery cases pass in checkpoint68 | Remaining native/scenario/lifecycle acceptance; finite ready Linux capacity repeated in checkpoint68 |
| 5 - Dashboard/workflow | Light Hugeicons overview/events/alerts/incidents/manual investigations, baseline/identity/sensor/user/audit/settings administration and shared header locally verified; checkpoint65 passes172 real browser journeys with session lifecycle guards | Complete combined scenario/release acceptance |
| 6 - Hardening/release | Boundary controls/scans, session availability, local encrypted restore and bounded polling verified; checkpoint71 adds real in-flight API/CLI recovery, final75-case Linux acceptance and restored service readiness; recorded Zeek security gate remains failed | Database/native resilience, managed/off-host recovery, image remediation and release acceptance |
| 7 - AI | Planned; unsupported enablement now fails closed in every environment ([checkpoint 49](49-ai-credential-boundary.md)) | Repository-supplied credential and evidence/egress/provider/injection/review gates |
| 8+ - Enrichment/enterprise | Full retained scope planned | Specific dependencies, boundary/production approval gates |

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
