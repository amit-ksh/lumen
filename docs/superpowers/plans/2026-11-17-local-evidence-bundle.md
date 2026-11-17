# Local evidence bundle implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Implement the complete local MG-070 evidence-bundle API without enabling AI.

**Architecture:** Explicit projections and bounded graph, scoped HMAC aliases and a
separate local citation map; existing authorized helpers in the same authenticated transaction and existing
head/session/user locks.

**Tech Stack:** Pinned Python3.13/Pydantic/FastAPI/SQLAlchemy/PostgreSQL18.7;
existing generated TypeScript client. No new dependency, secret or migration.

**Spec:** ../specs/2026-11-17-local-evidence-bundle-design.md; ADR-0040.

## Global Constraints

- Agentless synthetic metadata and human investigation only; AI off and no key use.
- Full retained scope MG-070-075 and release gates remain; no scope reduction.
- Bounds5 alerts/30 matches/105 events/15 windows/5 episodes/161 local refs/262144 UTF-8 bytes.
- Original confidence/time/revision/witness semantics, no raw identifiers or human text in minimized facts.
- Dedicated10/user/min and100/tenant/min; domain transaction5s, existing statement3s and auth lock1s.
- User requests autonomous routine decisions and checkpoint commits; no push/deploy.

## Review Focus

- Positive detection and human writes must obey existing tenant-head ordering during composition.
- Concurrent revocation remains ordered by existing authority locks and next request rejects old authority.
- NET-003 original anchors outside5 witnesses and multiple windows retain original predicate and sampling.
- Cross-kind equal UUIDs and shared events keep valid aliases/navigation without new raw-event privileges.
- Transaction cancellation/byte overflow/corrupt stored facts produce a safe error and healthy following request.

### Task 1: Install validated local evidence contract and composer

**Files:** Create apps/api/src/mediguard_api/ai/{__init__,schemas,projection,aliases,assembly}.py;
modify auth/proofs.py; create apps/api/tests/test_evidence_{contract,projection,aliases,assembly,proofs}.py.
**Interfaces:** EvidenceBundle, BundleFacts, make_bundle, scoped_aliases,
SelectedEvidence, assemble; consume approved investigations.schemas DTOs.

- [x] Adapt verified scratch119 tests to installed imports, run missing-module/purpose reds.
- [x] Install exact candidate modules with imports adapted; add only evidence_reference purpose to SessionProofs.
- [x] Run all119 units, lint/format and full source typing, compare actual source identity.
Expected:119 cases pass; no scratch-module import, no installed route or provider inferred.
- [x] Record results; task1 independently testable, checkpoint commit only after required review/gates.

### Task 2: Actual authenticated bounded evidence API

**Files:** Create ai/service.py, ai/router.py; register factory.py;
create tests/integration/test_evidence_bundle.py.
**Interfaces:** prepare(context:AuthContext,kind:IncidentKind,identifier:UUID)->EvidenceBundle;
GET route returns EvidenceBundle and existing error envelopes.

- [x] Track empty manual endpoint test and observe actual404 before implementation.
- [x] Add all-role/type/foreign/revoked/mixed/native window/injection/corrupt/budget/concurrency/deadline cases before relevant implementation, observe their actual failures.
- [x] Reuse current helpers in the existing authenticated transaction with route-local5s timer;
validate members count/cursor, compose exact bundle, use existing budget and safe errors.
- [x] Run all new real HTTP/PG cases with --require-postgres and no skipped cases.
Expected: exact local facts, consistent snapshot, current auth, no audit/domain mutation,
actual multi-statement5s cancellation503 and following connection/request healthy.

### Task 3: Generated contracts and user-facing consumer compatibility

**Files:** Maintained OpenAPI/client generated outputs and actual wire/client tests;
only generator source or shared tests if required by real new schema.
**Interfaces:** New authenticated GET operation, no mutation/CSRF privilege change.

- [x] Run maintained api-generate, fix only genuine generator incompatibilities with tests first.
- [x] Add actual native wire samples for success/error and prove complete operation coverage;
run client/type/contract drift checks and affected API/browser regression.
Expected: actual inventories measured, no hand-edited generated files, existing consumers pass.

### Task 4: Acceptance, fresh review and checkpoint commit

**Files:** docs/104-local-evidence-bundle.md, relevant risk/traceability/backlog/roadmap/state;
generated CONTENTS via existing generator.

- [x] Run required full backend command, relevant browser/accessibility and production/package gates;
record failures/skips and unchanged private configuration/stash.
- [x] One fresh-context whole-change review, fix important findings in one TDD pass;
retain any deferred minors and explicit rulings.
- [x] Update actual evidence/docs, source and staged secret/private checks; commit accepted checkpoint.
Expected: local MG-070 accepted from installed evidence only; MG-071-075 and all independent release gates remain.
