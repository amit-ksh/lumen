# PostgreSQL Security Maintenance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Qualify and apply the exact PostgreSQL18.7 security maintenance patch while preserving every existing project row, credential, volume and feature.

**Architecture:** Keep the current modular monolith and existing Docker PostgreSQL topology. Use direct native PostgreSQL backup/restore/maintenance in uniquely owned labs before controlled developer maintenance; add no operational framework.

**Tech Stack:** Pinned PostgreSQL18, Docker Desktop Linux engine, Python3.13, SQLAlchemy/pytest, existing Windows private-file/DPAPI facilities.

**Spec:** [checkpoint102](../../102-postgresql-security-update.md); ADR-0011 and original backup/recovery requirements.

## Global Constraints

- Existing synthetic, agentless, metadata-only, human-investigation boundaries remain.
- Preserve `.env`, `.env.test`, delivery credentials, user stash and named developer volume.
- Keep source/credential material out of output and source control; no plaintext dump files.
- Keep every backend/browser/capacity assertion and strict image identity; no timeout weakening.
- No push, deployment, capture or external provider enablement; complete retained scope remains.

## Review Focus

- A stale running18.6 server must fail the actual runtime qualification even if configuration strings agree.
- A minor-image replacement must preserve exact rows, credential authority, schema and volume identity.
- Old or newly rebuilt indexes and collation metadata need observed checks before healthy-runtime claims.
- A failed restore/upgrade must not affect developer or unrelated containers/data.
- Partial tests or a clean package subset cannot close complete runtime/security/release acceptance.

### Task1: Actual runtime red and coherent pin

**Files:** tests/integration/test_postgres_runtime.py; infra/compose/compose.yaml; infra/compose/test.yaml; .github/workflows/quality.yml; tests/integration/test_database_recovery.py.
**Interfaces:** Consume existing pg_engine and official registry receipt; produce one verified18.7 digest across all runtime consumers and an actual server-version qualification.

- [x] Add native PostgreSQL version/configuration test; run against existing isolated18.6 and record the real red.
- [x] Pull/inspect exact official candidate and verify native binary version before replacing consumers.
- [x] Update all four strict pin consumers; keep every old assertion and all feature code.
- [x] Prove new runtime/config identity in an owned lab, then run appropriate functional/recovery/browser and security gates.

### Task2: Data-preserving upgrade rehearsal and maintenance

**Files:** Existing private runtime helpers/readiness tools are reused; no new permanent control plane. Record bounded receipts under ignored artifacts.
**Interfaces:** Consume verified source synthetic DB and repository-local configuration; produce encrypted backup plus exact row/schema/audit/index/version comparisons and cleanup evidence.

- [x] Inspect existing volume/container/source/schema/extensions; take a consistent encrypted snapshot using native pg_dump and same-user DPAPI.
- [x] Restore to a fresh owned18.6 lab, physically replace only its container with18.7 on the same owned volume, and verify rows/index maintenance/audit/authority.
- [x] Address fresh-review original-receipt, full-cluster rollback, both-port and completed-worker-sweep findings; preserve tests and actual owned failure/recovery evidence.
- [x] Run required candidate gates and preserve findings; do not promote on partial evidence.
- [x] Quiesce only revalidated project writers, take a fresh private backup and upgrade the existing developer container while preserving the named volume and every original row.
- [x] Recheck actual server/index/schema/private/stash/readiness and restore configured services; retain rollback material and remove only owned disposable resources.

### Task3: Evidence, review and checkpoint

**Files:** docs/102-postgresql-security-update.md; issue/risk/roadmap/environment/test/traceability/state documents; generated CONTENTS via its existing helper.

- [x] Record actual gates, failures, limitations and security findings; preserve MG-070 as the next independent feature.
- [x] Review full diff, scanner results and protected/source/private/stash inputs; final edited-content scan and staged-byte comparison gate the commit.
- [x] Prepare the completed checkpoint for its local commit after final staged checks; keep the full goal and continuation active.

Acceptance:1437 backend,252 browser,309 clients,21 fresh18.7 capacity; all13 restored readiness checks. Exact52-table/520-row source authority and volume preserved33.40s. Final inventory678/links481/protected7/patch3 and zero15-file delta secrets. Original shared-rate failure and image findings remain explicit; MG-110 then MG-070 next. The local commit is executed only after staged bytes and final scanner checks pass.
