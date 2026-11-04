# 02 — Requirements and Acceptance Criteria

Requirement IDs are stable; tests and backlog issues should reference them.

## Functional requirements

| ID | Requirement | Acceptance evidence | Priority |
|---|---|---|---|
| FR-001 | Admin manages tenant-scoped demo devices | API/UI tests; invalid fields rejected | P0 |
| FR-002 | Admin creates a sensor and receives a one-time token | Raw token shown once; only hash stored | P0 |
| FR-003 | Authenticated heartbeat updates server-side last-seen/health | Integration test | P0 |
| FR-004 | API derives sensor/tenant from credential | Body spoofing ignored/rejected | P0 |
| FR-005 | Forwarder reads Zeek JSONL `conn.log` and sends batches | Fixture-to-DB test | P0 |
| FR-006 | Ingestion is idempotent across retries/replay | Duplicate batch creates no duplicate event/alert | P0 |
| FR-007 | Preserve source time and server receive time separately | Clock-skew contract test | P0 |
| FR-008 | Resolve device using server-managed mapping | Unknown/ambiguous IP remains unresolved | P0 |
| FR-009 | Admin manages approved peers/services with rationale | Actor, timestamp and baseline version recorded | P0 |
| FR-010 | NET-001 detects peer outside baseline | Positive/negative scenario tests | P0 |
| FR-011 | NET-002 detects unexpected port/service | Positive/negative scenario tests | P0 |
| FR-012 | NET-003 detects repeated failed connections | Threshold/window boundary tests | P0 |
| FR-013 | SYS-001 detects overdue sensor heartbeat | Does not label device compromised | P0 |
| FR-014 | Alerts include rule ID/version, facts and event references | Evidence completeness tests | P0 |
| FR-015 | Analyst lists/filters/views alerts and incidents | API/UI tests | P0 |
| FR-016 | Analyst adds note and changes incident status | Authorization and audit tests | P0 |
| FR-017 | Dashboard exposes sensor health, capture scope and identity confidence | Empty/stale-state review | P0 |
| FR-018 | Sensitive admin/analyst actions create audit events | Hash chain verifies; mutation audited | P0 |
| FR-019 | All tenant-owned data access is tenant scoped | Cross-tenant negative tests | P0 |
| FR-020 | Demo fixtures are synthetic and labelled | Data/repository review; UI banner | P0 |
| FR-021 | Optional AI summary consumes only curated evidence | Schema, injection and provider-failure tests | P1 |
| FR-022 | Optional DNS enrichment leaves canonical event ID semantics stable | Contract tests | P1 |
| FR-023 | Export selected events/incidents as CSV | Escaping, auth, tenant and size tests | P1 |

## Non-functional requirements

| ID | Requirement | Acceptance evidence | Priority |
|---|---|---|---|
| NFR-001 | Reproducible local setup from lockfiles/docs | New-machine walkthrough | P0 |
| NFR-002 | Reject malformed, oversized and unauthenticated ingestion | Negative API tests | P0 |
| NFR-003 | No payload is stored or sent to AI | Schema/log review and assertions | P0 |
| NFR-004 | Secrets absent from repository/logs | Secret scan; log tests | P0 |
| NFR-005 | Passwords use modern adaptive hashing; sessions protected | Auth/config review | P0 |
| NFR-006 | List endpoints paginated and bounded | API tests | P0 |
| NFR-007 | UI keyboard usable with loading/empty/error states | Accessibility review | P0 |
| NFR-008 | Event-to-alert latency measured | Repeatable performance test | P1 |
| NFR-009 | Backup/restore process documented and exercised | Restore rehearsal | P1 |
| NFR-010 | Dependencies/image tags/tool versions pinned | Lockfiles and CI checks | P0 |
| NFR-011 | Retention configurable and deletion verifiable | Retention integration test | P1 |
| NFR-012 | Audit append-only at application layer and hash-verifiable | Tamper-detection test | P0 |

## Initial MVP performance profile

These are engineering targets, not production SLAs: ingest 1,000 synthetic Zeek connection records without loss; tolerate duplicate replay; sustain a measured local rate of at least 20 records/second; and create an alert within 5 seconds after the related event is committed. Record hardware, Zeek version, dataset size and p50/p95. Revise targets only through a documented decision.

## Definition of Done

A feature is done only when requirements are met; normal/boundary/failure tests exist; authorization/tenant scoping is tested; no secret/PHI/payload leakage is introduced; UI copy reflects evidence accurately; relevant logs/metrics exist; docs and ADRs are current; lint/typecheck/tests/build pass; and the PR reports actual test evidence and limitations.
