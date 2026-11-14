# 10 — Security Threat Model

[Header-only runtime evidence](41-zeek-header-verification.md) hardens TH-003/004/014 by disabling all analyzers before the framing/transport allowlist, first-packet reassembly, content delivery, signatures and non-connection log streams. Containers accept only constructed headers and have no network/capabilities, arbitrary input/interface CLI, application data or Docker socket. This does not replace the rejected payload probe or establish live safety. The pinned image's actual failed vulnerability scan is tracked as MG-107/R-029; source inspection and disabled unused tools do not close findings without triage/re-scan.

[Reviewed source evidence](40-reviewed-source-sessions.md) extends TH-001/004/005/014/015 with server-derived sensor ownership, packaged synthetic input pins, immutable replay identity and clock, same-sensor credential/segment constraints, minimized atomic audit, post-commit response-loss recovery and separate source/contact budgets. Source IDs, cookie sessions, client paths/manifests and declared capture modes confer no machine authority. This is fixture registration; event/outbox/forwarder guarantees, verified Zeek analyzers, deployed controls, storage quotas/retention and independent review remain required.

## Scope and assets

[Audit HTTP evidence](58-audit-read-and-verification-api.md) / ADR-0034 extends
TH-005/006/011/015 with current-admin/tenant reads, minimized projections, signed
actor/filter/purpose positions, exact sequence text, read-only locked-head
verification and bounded rates/SQL/locks. Read deadlines precede authorization
locks, which a real HTTP contention test found could otherwise wait first.
Incomplete and unavailable results are separate from invalid chains; missing
head cannot bypass authentication. Local verification cannot rule out privileged
consistent rewrite. No external anchor, production assurance or compliance is
claimed. Audit UI, independent review and retained release gates remain.

Covers dashboard, API, DB, Zeek sensor/forwarder, ingestion, identity mapping, rules, audit and optional AI. It does not claim a complete QNX-device threat model because no agent/device internals are in scope.

Assets: sensor credentials, user sessions, tenant boundaries, inventory, network metadata, baselines, alerts/incidents, audit integrity, AI provider keys/egress settings, build pipeline and deployment secrets.

Threat actors: external web/API attacker; compromised or malicious lab endpoint generating crafted metadata; stolen sensor credential; malicious authenticated user/cross-tenant user; privileged insider; prompt injection embedded in attacker-controlled host/service strings.

## Threats and required controls

| ID | Threat | Required controls |
|---|---|---|
| TH-001 | Forged sensor/device identity | Derive sensor/tenant from credential; server-side device mapping; spoof tests |
| TH-002 | Replayed batch | Idempotency fingerprint, unique constraint, bounded batch/rate limit |
| TH-003 | Malformed/oversized record | Schema validation, bounds, dead-letter, fuzz/boundary tests |
| TH-004 | Stolen sensor token | Hash, rotate/revoke, TLS, least privilege, audit |
| TH-005 | Cross-tenant IDOR | Tenant-scoped helpers; negative test for every resource |
| TH-006 | Unauthorized incident/baseline change | RBAC, rationale, audit, immutable history |
| TH-007 | Stored XSS from hostname/domain/service | Output encoding, no raw HTML, CSP, bounds |
| TH-008 | SQL injection | Parameterized ORM/query API, least-privilege DB role, tests |
| TH-009 | Prompt injection via metadata | Treat strings as data; fixed policy; no tools/actions; output validation |
| TH-010 | Sensitive metadata sent to AI | Disabled by default, minimization/pseudonymization, provider review |
| TH-011 | Audit tampering | Append-only app interface, hash chain, restricted DB roles; external anchor later |
| TH-012 | Capture blind spots/drop | Coverage banner, sensor health, no “safe” status |
| TH-013 | Dependency/container compromise | Lockfiles, image pinning, SBOM, SCA, secret scan |
| TH-014 | Session theft/CSRF | Secure cookies, CSRF defense, SameSite, expiry/rotation |
| TH-015 | Unbounded exports/lists | Pagination, limits, rate limits, auth and audit |

## Baseline controls

TLS in deployed environments; Argon2id or reviewed modern adaptive password hash; HTTP-only/Secure/SameSite cookies and CSRF defense; server-side roles; tenant scoping; hashed/revocable sensor tokens; bounded fields/body/batch/page size; parameterized queries; SCA/secret/container scanning; SBOM; restricted DB/filesystem permissions; auditable sensitive changes.

## AI-specific rules

LLM receives curated evidence only, not unrestricted DB/network access. Hostnames, DNS, service labels and notes are untrusted data. No model tools capable of changing baselines, severity, status, credentials or device configuration. Factual claims cite evidence IDs; unsupported claims are rejected/marked hypotheses. AI cannot suppress/close alerts or recommend device removal. Log provider/model/prompt-template/evidence IDs and validation result without retaining unnecessary sensitive prompt text.

## Security review gates

Before demo: threat review, dependency scan, auth/tenant tests, input-size tests, XSS checks, token review, audit verification and AI-off verification. Before customer pilot: independent penetration test, deployment hardening, incident response, backup/restore, privacy/security review and network-change approval.

## Implemented authentication controls (5 November 2026)

[ADR-0012](adr/ADR-0012-browser-authentication-and-session-lifecycle.md) and [authentication evidence](33-authentication-and-access.md) link TH-005/006/008/014/015 to current user/session code and real PostgreSQL/API tests. Tested controls include tenant-scoped object queries/composite session-user FK, current server role/version checks, last-admin protection, CSRF/Origin, cookie/expiry/rotation/revoke, bounded requests/pages/password work, committed shared throttles, minimized errors/logging and commit-before-response failure handling. These controls apply to implemented resources; every future resource must add its own tests. HTTPS-cookie ASGI tests do not verify deployment TLS, proxy trust, DB role permissions, distributed abuse resilience or independent penetration testing.

[Inventory evidence](34-inventory-and-static-identity.md) extends TH-005/006/008/015 controls to every implemented segment/device/mapping/history endpoint, foreign-parent constraints, server roles, CSRF/Origin, optimistic concurrency and five commit-failure paths. Effective versions and ambiguity protect against falsely attributing metadata by IP alone. Device archive is administrative inventory state and cannot control hardware. Untrusted labels are returned as JSON data; real UI encoding/XSS verification remains required when wiring these APIs.

[Sensor evidence](35-sensor-credentials-and-heartbeat.md) adds TH-001/004/005/014/015 controls: credential-derived tenant/sensor, MAC before DB lookup plus stored HMAC/key/revocation checks, separate bearer/cookie authority, one-time secrets, atomic rotation/revoke, same-sensor receipt FK, typed idempotent contact without stale-ACK refresh, shared budgets and safe clock states. Current endpoint role/tenant/CSRF/concurrency/commit-failure tests do not establish full ingestion ownership, deployed TLS/proxy, capture validation or distributed abuse assurance.

[Seed evidence](36-demo-seed.md) adds explicit development/loopback/database/schema gates, protected initial secret delivery, target/proof/digest binding, transaction advisory serialization, safe before/after commit retry and no operator-data reset. The initial bundle is private plaintext for a synthetic local lab; same-user/administrator/SYSTEM compromise and storage durability/private backups remain operational risks. CLI errors never echo raw exceptions or secret bundle values. No deployed environment seeds automatically.

[Baseline evidence](37-baseline-publication.md) extends TH-005/006/008/014/015 to current approved-policy reads/publication: tenant and nested-parent authorization, composite tenant/same-revision peer FKs, current administrator/owner validation, Origin/CSRF/shared budgets, bounded full snapshots, competing-version conflict and atomic audit/commit rollback. Immutable effective revisions preserve prior approvals and prevent policy resurrection after expiry/retirement. The data-only demo phase refuses operator conflicts and does not reissue credentials. Privileged SQL/configuration-owner compromise, trusted clocks, future ingestion/evidence consumers, actual UI encoding and independent deployment review remain open.

[Client evidence](38-browser-contract-and-client.md) adds TH-003/005/007/014/015 controls at the browser boundary: reviewed generated operation eligibility, encoded relative paths, cookie/CSRF transport, closed runtime records, safe bounded JSON/errors, session-generation race rejection and no retry after uncertain mutation outcome. Synthetic native-browser tests verify HttpOnly cookies, Origin/CSRF, real gzip and standalone validators under strict CSP. These do not prove deployed application CSP or real browser workflow authorization. Server checks remain mandatory; eventual query/session providers must clear already-returned resource state when identity changes.

[Live workspace evidence](39-live-inventory-workspace.md) now exercises TH-003/005/007/014/015 in actual session/inventory flows: per-identity/epoch queries, hidden and cleared data before transitions, rejected late responses, current 401, no stored secrets/resources, cross-tab invalidation, role-aware admin forms and safe untrusted names. Real PostgreSQL response-loss and version-conflict tests require explicit reconciliation. Native dialog focus and mobile containment fixes preserve usable security/error flows. This extends current-resource evidence; it does not replace server tenant checks, future-resource testing, deployed headers/TLS/proxy or independent review.

[Checkpoint95](95-selected-metadata-csv-api.md) extends TH-003/005/007/008/011/014/015
controls to selected CSV preparation: strict closed/capped input, current
analyst/admin cookie/Origin/CSRF authority, tenant-bound all-or-nothing SQL,
dedicated budgets, bounded literal-text CSV and minimized transactional audit.
No partial output or prepared fact survives selection/audit failure. The strict
wire gate covers the new operation and additive export audit projection.
[R-030](12-risk-register.md) remains open for external file copies and spreadsheet
editing/resaving; preparation is not delivery and initial text markers are no
universal downstream formula guarantee. All selected functional cases pass across recorded segments. Browser download
acceptance remains required; server checks never depend on browser eligibility.
