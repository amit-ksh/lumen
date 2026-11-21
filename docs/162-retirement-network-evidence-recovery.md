# Checkpoint 162 - Original network evidence in retirement recovery

[MG-066/067](22-issue-backlog.md) · [FR-014/019 and NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0028](adr/ADR-0028-typed-investigation-evidence.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## Observed failure and correction

The real PostgreSQL regression retired the three synthetic case types, captured a trusted recovery point and then modified an original network match. Changing its responder port, evaluation reason or observation time made the investigator evidence endpoint return HTTP 503. Recovery still accepted the candidate because its membership rows and match counts agreed. All three new regression cases failed before the fix.

The investigator API and recovery now share the tenant-scoped match query and original positive fact checks. The query binds the event, evaluation and alert, including the responder tuple, rule version and digest, active source and NET-003 eligible admission. Recovery streams its results, validates each persisted reason, rule catalog and baseline, and verifies that each event falls within the original alert time range and grouping bucket. Every expected match must pass. A mismatch raises the fixed recovery code `investigation_retirement_detector_mismatch`.

The baseline cache includes tenant and revision identity because the offline recovery Session can inspect several tenants. The existing API callers and window projections use the shared validation. The generated API and portable version 7 contracts match their checked definitions. [Investigator reads](../apps/api/src/mediguard_api/investigations/service.py) · [Retirement recovery](../apps/api/src/mediguard_api/retention/investigation_recovery.py)

## Verification

The four focused PostgreSQL regressions passed in 40.24 seconds. They cover the three reproduced changes and loss of an eligible NET-003 admission. Each first checks that the normal evidence request returns 503, then checks recovery capture, portable comparison and direct comparison. The broader affected run passed 56 API and recovery cases in 397.26 seconds. This run includes role and tenant boundaries, typed identifiers, pagination, original positive facts, failure snapshots, erasure, receipts and recovery. The focused run includes the subsequently added NET-003 case. [Regression cases](../tests/integration/test_investigation_recovery.py)

Both connected desktop and mobile viewer journeys passed in 1.4 minutes. They exercised the real overview, peers, rule witnesses and related cases on isolated services.

A read-only snapshot of the synthetic developer database supplied the encrypted 327,697-byte archive. Its independently restored clone upgraded to schema 0030 and retired a manual, network and sensor case through the public API. The second encrypted archive of 340,542 bytes restored all 62 tables, 663 rows and 220 indexes. Direct comparison and the portable record verified all three approvals against the restored evidence. Restored receipt lookup returned all three original decisions and each case remained hidden. Both verifiers rejected the older restore point. Empty rollback, refusal after policy and retirement history, and the concurrent-reader lock guard passed. The two disposable databases were removed by verified identity. This rehearsal took 47.11 seconds.

Ruff and strict typing passed. The API wheel and source archive built from the pinned offline backend. An initial build invocation disabled build isolation and lacked Hatchling in that environment. Using the declared isolated build backend completed successfully. OpenAPI and all 96 generated browser operations matched.

The broader unit run reported 900 passes and one stale assertion expecting 85 operations. The checked contract and current factory define 105, including 96 browser operations. The test now asserts those current counts and continues to check every operation's client classification and the exact exported schema. All five contract cases passed in 29.41 seconds after that correction. [Contract checks](../apps/api/tests/test_openapi_contract.py)

The final staged whitespace check passed, all 18 changed local Markdown targets resolved and the local secret scan found zero findings across the 10 whole checkpoint paths. Strict typing passed on 177 sources and Ruff formatting on 587 files. The production web build evidence is in [checkpoint 160](160-investigation-retirement-dashboard.md). Fresh dependency and image scans, capacity qualification and broader release acceptance remain under their existing roadmap issues.

## Shared demo and next work

Automatic approval review rejected shared promotion because the broad development request did not explicitly authorize stopping the shared services, migrating their database and fast-forwarding main. The prepared preflight and rehearsal are recorded in ignored artifacts. The shared demo remains on schema 0027. Its protected upgrade to schema 0030 needs explicit approval.

Under MG-066, positive evidence and witnesses, configuration/identity records and audit history still need their reviewed lifecycle policies. Managed recovery and RPO/RTO remain under MG-067/103. The full roadmap and release gates remain open. [Implementation state](implementation-state.md) · [Full retained feature ledger](28-implementation-roadmap.md#full-retained-feature-ledger)
