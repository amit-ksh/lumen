# Checkpoint 115: Retention lifecycle design and native qualification

Status: retention plan completed; mandatory PostgreSQL/API qualification running.
Base bc6c094. MG-066/063/064/067/091/092/099; NFR-011 and linked FR/NFR in plan.
Previous goal turn is progress: b230bcb restores original services and rejects an
incompatible image-library swap; bc6c094 fixes a reproduced CLI disclosure defect,
integrates boundary tests, and passes 1,040 non-PostgreSQL cases.

Read AGENTS, implementation-state/roadmap/backlog, feature-plan/database-auth and
implementation/environment/release skills; scope, requirements, privacy, threat,
quality and relevant ADRs. Actual source review covers every Alembic model import,
source registration/completion, ingestion receipts, worker leases and head locks,
window finalization/evidence, human workflow, audit, workspace settings, CSV and
Forwarder transport. No source/schema/configuration/dependency change is made.

## Reviewed retention plan

[MG-066-D1](mg066-retention-plan.md) preserves the complete entity-specific
commitment. Three design reviews reject naive timestamp deletion and completed-
source deletion without a replay fence; the selected design uses explicit source
expiry, finalized/terminal work, evidence pins, bounded resumable cleanup and
transactional audit. Final clock review includes terminal task/job finish times,
and copy review distinguishes DB deletion from browser/download/backup erasure.

Actual registered source metadata has 51 tables and 131 FK constraints. The
ignored checkpoint115-retention-model-graph.json is a local source inventory,
not a database migration/purge test. Its graph identifies nine leaf-first target
classes and four external FK edges into positive evidence. No relationship is
changed to CASCADE, and no data is deleted to demonstrate eligibility.

The plan names policy/run contracts, additive migration/index/rollback needs,
source/read/export/worker/Forwarder consumers, light Hugeicons UI, all auth/tenant/
clock/lease/crash/replay/pin tests and later investigation/audit/backup lifecycles.
ADR-0022's receipt lifetime must be explicitly amended when expiry is implemented;
before expiry exact retries remain unchanged, after an authorized expiry the
same source halts410 and cannot silently recreate events or a new simulation ID.
No nonfunctional setting is exposed, no ADR/migration number is reserved, and
this plan does not satisfy NFR-011 or complete MG-066. Routine implementation can
proceed under the existing goal; there is no new external disclosure approval.

## Mandatory native gate in progress

The current service doctor passes before launch. The exact current command is:

```powershell
.venv/Scripts/python.exe -m pytest --require-postgres -m "not capacity" -q --junitxml=artifacts/checkpoint115-native.xml
```

It runs on the existing isolated mediguard_test DB, owned random schemas with
empty-to-head migrations and fixture-owned cleanup. Developer DB/volumes are
not reset, restored, reseeded or migrated. The environment whitelist forces AI
disabled and reads no unrelated provider key. Full gate includes current real
PostgreSQL/auth/tenant/CSRF, source/ingest/replay/worker/history/human and AI-local
cases in addition to the current non-PostgreSQL suite. Capacity remains a separate
required gate; no full native/browser/capacity acceptance is claimed yet.

Running exec session: 92270. Resume this exact handle with write_stdin and inspect
terminal status before deciding on any restart. An observation timeout is not a
failed test or missing process. The controller writes checkpoint115-native.log,
checkpoint115-native.json and native.xml when the command is terminal. Its initial
readiness log is checkpoint115-start-doctor.log. The source test baseline is
bc6c094 even if subsequent documentation commits advance HEAD.

A running handle is verified during this checkpoint; that is pending evidence,
not a passing test. Do not start another full gate while it is live. Preserve
failures and fix actual reproduced causes before rerunning affected cases.

## Verification, limits and next work

Final generated inventory contains742 paths;608 checked document links resolve.
Eight protected config/fixture/lock files and three Zeek patch hashes are unchanged.
Standard unchanged secret detectors scan all nine changed files with zero findings
in3.31s; final document additions are checked again before exact staging. Three
private application hashes and the user stash match their recorded baseline.
Only documentation/inventory changes, and the live native gate is not restarted.
No source tests/build are invented for this planning-only change.
Current retention stays not_configured. No private setting, developer data,
provider, SIEM receiver, runtime image, module or credential is changed.

Next: finish the existing native gate, inspect actual results, then implement
MG-066-D1's first coherent vertical slice with all consumers and owned synthetic
acceptance. Continue every later retention class, MG-111 receiver remediation,
MG-075/084 reviewed egress and all retained P1/P2/native/capacity/recovery/independent
release gates. Image advisories remain blockers; this is no release waiver.
