# Checkpoint 116: Source-retention storage foundation

Status: isolated storage/request foundation qualified; runtime retention disabled.
Base3c9a7b3; branch codex/mg066-retention. MG-066; NFR-011 and linked FR/NFR.
[ADR-0045](adr/ADR-0045-source-retention-state.md) implements the first schema
foundation of [MG-066-D1](mg066-retention-plan.md). This does not complete the
coherent source-retention slice, NFR-011, a sprint, or the application goal.

## Workspace and observed baseline

Primary D:/personal/apps/mediguard remains on its accepted source/schema20 while
its full PostgreSQL/API gate runs in exec session92270. Do not restart that run
from silence or an observation timeout. Read actual terminal output when ready.
This implementation is isolated at
C:/Users/<user>/.codex/worktrees/mediguard-retention/mediguard, created through the
app's managed worktree tool and attached to this chat. It uses the existing Git
repository, a codex branch, and its own Python environment. No unrelated worktree
is modified. No private configuration or developer/test data is copied.

Locked offline sync initially stops on a missing mypy2.4.1 cache wheel. Normal
locked sync succeeds20.60s using the existing unchanged versions and Python3.13.18.
The pre-change export/audit/database-configuration baseline passes64 cases3.76s.
No manifest or lockfile changes, new dependency, provider or second Docker daemon.

Read AGENTS, implementation/database-auth and worktree skills, current state,
requirements/privacy/backlog/roadmap, plan and applicable ADRs. Inspect all schema-
head callers, migration tests, policy/rationale/lease patterns and actual source/
completion fixtures before editing. Request tests initially cannot collect because
the retention module does not yet exist; this is not28 assertion failures.

## Implementation and review

- Add immutable tenant-owned policy revisions and durable source-run state. Bind
  actor, actual source/completion, exact enabled policy/duration through composite
  FKs. A disabled/null approval cannot authorize a non-null run duration.
- Add exact24-hour duration/deadline/fence checks, bounded lease/progress state,
  nine nonnegative observed counters and unique tenant/source expiry identity.
  Preserve source/completion/approval parents with RESTRICT, not CASCADE.
- Add a positive monotonic run revision. Finite attempts may reset, and a phase
  may not advance through failures; neither prevents stale explicit retries from
  acting on a new failure. Actual worker/retry consumers must increment/check
  this revision transactionally before they are exposed.
- Add migration0021, Alembic imports and the isolated schema-head update. Migration
  creates no policy, run, default period or job. Downgrade uses bounded exclusive
  locks and refuses populated/concurrently changing approval/expiry state. Empty
  downgrade/upgrade preserves all51 old tables' actual rows, verified in owned DB.
- Add closed typed policy and one-source operation requests. Reuse RequestContract,
  existing rationale and Unicode-control validators. Reject caller authority,
  clocks, destination/SQL scope, malformed/implicit immediate periods and extra
  secret-like fields without echoing values.
- Update only affected migration tests: exact new table inventory and current-
  head assertion after rollback failure. Historical successful revisions retain
  their original literal targets. No assertion or detector is disabled.

No retention router, worker, read/replay fence, editable workspace setting or UI
control is enabled. Raw storage inserted by relational tests does not establish
source eligibility or operational fencing. All those consumers and crash/tenant/
human-browser acceptance remain required before enabling the feature. The plan
also retains every later entity/audit/backup/external-copy lifecycle.

## Actual native and static evidence

Each storage run creates its own uniquely labelled immutable PostgreSQL18.7
instance, generated private password, dynamic loopback-only port, tmpfs storage,
512MiB/one CPU/pids128. Tests use owned random schemas; original containers and
developer DB remain untouched. Each exact owned instance is verified and removed
in finally; state is retained, OOMfalse. No raw password is printed or persisted.

1. Initial selected gate:53 passes/one assertion failure43.73s. Actual parent
   deletion is blocked with23001; the test incorrectly expects23503. PostgreSQL's
   [error codes](https://www.postgresql.org/docs/18/errcodes-appendix.html) distinguish
   RESTRICT and foreign-key violation; [FK policy](https://www.postgresql.org/docs/18/ddl-constraints.html)
   defines immediate parent protection. Correct the exact assertion, not the
   constraint. Preserve the initial log/XML/JSON and removed instance identity.
2. Strengthened gate:55 passes41.85s, zero failures/skips,47.96s driver. Add named
   policy-parent protection, all-old-table row preservation and an actual
   America/New_York daylight-saving transition with exact150-day UTC duration.
3. Final after the run-revision review:56 passes50.08s, zero failures/skips,
   55.62s driver. This includes28 request cases and28 real PostgreSQL cases:
   tenant/source/completion/approval constraints, progress/lease/version/clocks,
   uniqueness/replay parents, empty/prior upgrade, populated and concurrent
   downgrade refusal, schema drift/readiness and prior Markdown rollback.
   Hashes bind model/contracts/migration/storage tests before and after this run.

Full Python lint passes; format checks290 files; strict CI runtime/script typing
passes159 source files. Four OpenAPI cases pass10.57s: unchanged78 total/69 browser
operations, no new public retention endpoint or generated snapshot modification.
Offline API source archive and wheel builds pass2.87s. The129-member wheel has
three retention modules byte-matching source and the isolated21 head/reviewed
run revision; source archive contains the exact new migration. Final SHA256:

- wheel:669c6b0711123a9e1fd2777287350ff8b0edb0e27d8eb20590c53a65e0a1e4f6
- source archive:3b434706eeb1d427455defba2e1779f98d302fc2dd2d26cfce3c7b4068304307

No installed-wheel runtime claim follows from inspecting package members.
Preserve both earlier native reports, reviewed-static-package.json and final
storage-reviewed.{json,log,xml} under this worktree's ignored artifacts directory.
The original full gate evidence belongs under D:/personal/apps/mediguard/artifacts.

Commands actually run include:

```powershell
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_retention_storage.py tests/integration/test_foundation.py::test_MG011_empty_migration_and_model_drift tests/integration/test_schema_health.py tests/integration/test_note_formats.py::test_markdown_downgrade_refuses_loss_of_interpretation_and_rolls_back apps/api/tests/test_retention_contracts.py -q --junitxml=artifacts/checkpoint116-storage-reviewed.xml
.venv/Scripts/python.exe -m ruff check apps/api apps/forwarder packages/contracts packages/runtime scripts tests
.venv/Scripts/python.exe -m ruff format --check apps/api apps/forwarder packages/contracts packages/runtime scripts tests
.venv/Scripts/python.exe -m mypy apps/api/src apps/forwarder/src packages/contracts/src packages/runtime/src scripts
.venv/Scripts/python.exe -m pytest apps/api/tests/test_openapi_contract.py -q
D:/personal/apps/mediguard/.tools/uv/bin/uv.exe build --offline --package mediguard-api --out-dir artifacts/checkpoint116-dist-reviewed
```

Final generated inventory has750 paths;624 checked document links resolve.
Eight protected config/fixture/lock files and three Zeek patch hashes match the
base. Standard unchanged detectors scan20 changed files, zero findings5.07s;
final document additions are scanned again. Original three private application
hashes and the user stash match; no private configuration is copied. Main code
still matches the original native baseline and uses head20; all13 readiness
checks pass2.40s. Its three original container IDs are healthy with unchanged
mounts. All three owned retention DB IDs are absent from successful filtered
Docker inventory queries. Exact staged-byte proof precedes the branch commit.
Do not merge or migrate the developer app from this foundation alone.
The implementation continues on this branch.

## Remaining acceptance and next issue IDs

Next MG-066: actual finalized/terminal coverage and evidence-pin eligibility,
server retention clocks, all source/read/export/worker guards, bounded durable
purge and audit, checked explicit failed-run recovery, complete authenticated
API/contracts, then real light Hugeicons Settings preview/approve/status/retry UI.
Do not expose a nonfunctional switch, start cleanup automatically, or erase any
shared developer data for a demo. Integration back to main needs the coherent
consumer/worker/UI acceptance and a separate data-preserving migration step.

Later MG-066 entity classes remain per the plan. The existing full native gate
session92270 remains live at the last actual poll; no full application pass is
claimed. Full browser/capacity, installed-package/runtime, fresh dependency/image/
SBOM/restore/independent gates are not rerun for this isolated storage component.
MG-111/107/109 image failures and MG-075/084 egress reviews remain open, alongside
the complete retained feature ledger. External AI stays disabled; no provider,
real traffic, payload, clinical control or new disclosure is introduced.
