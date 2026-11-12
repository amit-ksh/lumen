# In-flight API recovery and local handoff

Status: scoped acceptance passed, based on checkpoint 70, cdc94f6.
Issues: MG-031/033/035/037/091/093/099 and MG-002/005 local handoff.
[Requirements](02-requirements-and-acceptance.md),
[ingestion correctness](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[local topology](adr/ADR-0011-development-and-session-topology.md) and
[head locks](adr/ADR-0036-independent-worker-head-locks.md) apply.

## Scope and acceptance

Extend the existing installed API/worker/CLI journeys for NET-001 and NET-003.
Use only the owned random test schema, synthetic fixtures and generated test
credentials. Set a per-schema PostgreSQL application name to identify the owned
API connections. Hold receipt-table insertion with a real PostgreSQL SHARE lock;
observe the actual API INSERT, transaction ID and blocker PID before interrupting
the API. Earlier batch/event writes remain uncommitted. Do not replace handlers,
inject production crash hooks, alter clocks or stop shared database services.

Kill only the owned API/CLI trees. Require no committed event, batch, receipt,
event-ingested job or source clock; retain the audit sequence/hash and valid
chain. The pending CLI batch, input prefix and completion identity stay intact.
Restart the API on its original owned port, retain the user session, and require
ordinary CLI recovery to commit the exact original batch key once. Continue all
existing killed-worker lease, rule/evidence/finalization, human disposition,
replay and foreign-tenant checks.

The outage exposes a Windows cleanup race: the CLI can finish after poll but
before taskkill. Accept a failed kill only when the original Popen handle now
reports exit. A still-running child remains an assertion failure. Two small
cross-platform checks exercise both outcomes with an isolated Windows API stub;
actual Windows/Linux process journeys remain the primary acceptance.

README now leads with the implemented local app, exact frozen installation,
private credential location, separate service terminals, reviewed fixture path
and real test commands. The maintained detailed runbook remains docs29.
No application/API/schema/migration/rule/dependency/UI/provider/capture change.
Developer storage/services and all feature commitments remain intact.

## Actual results and corrections

- Initial read-only doctor: all 13 toolchain/config/service checks pass, including live,
  schema-ready API and web. No service restart, migration or seed is performed.
- Typed client: 246 passed, zero failures/skips; local-handoff-client.log.
- Initial process run 80062 exits 1: two setup failures in 34.49s. Store inspection
  preceded creation of the CLI's private parent directory. Move inspection until
  the actual CLI reaches its blocked insertion; no private-file guard is relaxed.
- Corrected setup run 35801 exits 1: two failures in 126.83s include the cleanup race.
  Preserve inflight-api-process-initial.log and -corrected.log as failure evidence.
- Cleanup race checks: two passed in 0.03s; touched Python lint/format pass.
- The old native 1969 and focused 69994 handles disappear after the environment
  stops; their logs have no terminal result. Preserve both as interrupted, not
  passed. The focused 58816 failure in 48.00s shows audit verification waiting behind
  the deliberately held table lock. Release that barrier after killing the owned
  client/API, then observe PostgreSQL-side disconnect before rollback checks.
- Resumed focused 94073 exits 1 in 98.97s: the CLI is still doing Windows private-file
  ACL work when the first-send observation expires. Its owned private temporary
  file timestamps confirm pre-send progress. Allow 180s for CLI startup/completion;
  no rule, actual 30s lease, identity, transaction or assertion threshold changes.
- Initial Linux 59769 builds successfully but exits 4 before collection because
  the one-off runner names a nonexistent diagnostic test. No tests ran. Owned
  container removed; inflight-api-linux.build.log/.regression.log/.proof.json
  preserve the mistake. Use the existing test_safe_test_diagnostics.py.
- Linux retry 5022 exits 0: 75 passed in 238.90s (3m59s), no failures/skips;
  inflight-api-linux-retry.regression.log. Image
  sha256:a2e63bee03ff04672123188f9bf6efbdb34bffe4d82b5a0fc59a0d953d2516e5.
  Test/helper hashes match inside the nonroot/read-only/capability-free image
  before pytest. No host mounts/socket or provider credentials; existing test DB
  network namespace only. Owned container exits 0 and is removed; matching proof JSON.
- Final static check 11814 exits 0: lint/format 223 files, strict mypy 126 source files,
  OpenAPI current; inflight-api-corrected-static.log. Collection 94051 reports
  1140 functional/2 capacity out of 1142; its earlier formatting failure is retained
  in inflight-api-final-static-collection.log. One 101-character line wrap is
  corrected while the final tests run; exact pre/post SHA256 and identical Python
  AST are bound in inflight-api-format-proof.json. No behavior changes afterwards.
- The changed helper also passes strict typing with all workspace sources:
  127 files, inflight-api-helper-mypy.log. Checking it alone cannot resolve the
  editable workspace package as typed; use the same combined source invocation
  as checkpoint 70 rather than suppressing an import.
- Final doctor passes all 13 checks after service restoration;
  inflight-api-final-doctor.log. Source scan passes 544 text files with zero
  findings; inflight-api-source-secrets.log. All 11 PowerShell blocks in README
  and docs29 parse, and their relative links plus this checkpoint's links resolve.
- Native 52238 exits 1: 11 passed, 2 failed in 1799.41s (29m59s),
  inflight-api-native-final.log. Both failures occur at the existing CLI's
  first-send 30s setup allowance, before its ACK gate is reached. New API/worker
  recovery, both cleanup unit cases and all seven other TCP cases pass.
  Apply the observed 180s CLI setup/exit allowance to those two existing cases.
  Their deliberately held ACK gets a bounded 300s observation window so native
  private-state and competing-owner checks can finish before the crash. Original
  HTTP retries, worker deadlines, event/group counts, owner exclusion, secret
  checks, replay/rotation and changed-origin rejection remain unchanged.
- Final-source Linux 72222 exits 0: all 75 cases pass in 200.60s (3m21s),
  inflight-api-linux-final.regression.log. Image
  sha256:4a52fc11e3e0f8be1a124e01cbc2e130fdc24217e41844ce1154e8b478196136.
  All four final test/helper hashes match inside the image before execution,
  including the formatted process test and corrected CLI observations. The owned
  nonroot/read-only/capability-free container exits 0 and is removed; matching
  final proof JSON. The existing test DB and its service configuration remain.
- Native CLI correction 68901 exits 0: 2 passed, 7 deselected in 885.24s (14m45s),
  inflight-api-native-cli-corrected.log. Crash after commit/before ACK, competing
  owner, original pending-batch recovery, restart, fresh-UID rotation, changed-port
  rejection, exact evaluations/groups/finalization/audit and secret-free output
  all pass. Together with the 11 unaffected passes above, every scoped native
  case has a passing execution. This is composed regression evidence, not a new
  all-green monolithic run or a complete 1140-case functional execution.
- Final handoff doctor exits 0 with all 13 checks passing after the tests;
  inflight-api-handoff-doctor.log. Final source scan exits 0: 544 text files,
  zero findings; inflight-api-final-source-secrets.log. All changed relative
  document links resolve, 11 PowerShell blocks parse, evidence prefixes are
  unique, generated inventory has 550 paths, and staged test bytes match the
  final Linux proof. Private configuration remains ignored; whitespace passes.

The full 1140-case backend, 172-journey browser gate, production web build,
capacity profile and locked dependency audits are not rerun for this test/docs
increment. Their prior evidence remains separate. No production source, package
manifest, lockfile, schema, generated API contract or UI changes.

## Resumed local environment

On 12 November, the old test handles are missing, both existing MediGuard database
containers are stopped and native service checks fail. The existing Docker engine
is running. Validate exact names, labels and image pins, then start only those two
containers. Developer persistent volume is retained; the disposable tmpfs test
database is recreated by PostgreSQL startup, not claimed persistent across stops.
Read-only developer schema 0018/51-table checks pass before hidden native API 24972,
worker 21296 and web 13212 launchers are started. Live/ready/web return 200. No manual
reset, container recreation, migration, seed or credential change. Actual proof:
checkpoint71-services-4a4aa8b42dc24070b384b80eb468891d.json. Check actual liveness
before reusing recorded IDs. Row-by-row equality across the environment stop is
not asserted. Other applications/services are left alone.

## Independent preparation for MG-107

Keep runtime, fixture and CI image pins unchanged. The selected build-text proof
now binds 10 exact upstream text files at d6ac56c. The unconditional fuzzers
subdirectory reference requires its CMake file, which immediately returns when
fuzzing is disabled. Include that file without fetching any corpus. The root
testing subdirectory still installs test helpers/data unconditionally; a future
candidate needs a reviewed build-only guard, not upstream captures.

Selective source acquisition initially verifies 2236 source/script/manual text
files, 24,038,052 bytes, against exact metadata sizes and Git blob hashes. Reject
capture/archive extensions, test-data directories and all fuzzing inputs before
any request. No full archive, clone or capture/corpus is obtained. The first
direct Windows tree attempt stops on a path guard after 1264 cached files; the
failing path cannot be reproduced afterwards. Retain the guard and use a flat
hexadecimal Git-blob cache, reusing only verified previous contents. Retry 74429
exits 0. Resolve both recorded relative symlink targets; zeek-path-dev.in points
to the root cmake_templates directory. Add all 12 exact referenced build templates
without widening any data exclusion. The final 2248-file manifest covers
24,062,958 bytes; every cached SHA256 is checked again and both main-source
symlinks resolve within that manifest. core-source-initial-proof.json preserves
the earlier subset. core-source-proof.json binds final paths/modes/blobs and
core-source-verification.json binds its digest. core-blobs holds text, including
symlink target text, not a runnable checkout. Safe Linux materialization and
source build remain required. One-off acquisition code remains ignored research
rather than an unqualified production fetch tool.

Thirteen pinned dependency trees contain 2637 metadata entries and expose Broker
CAF/cmake/prometheus and Paraglob libaca nested dependencies. No dependency blobs
are fetched. Refuse an implicit expected-lite redirect, then verify its explicit
same-host repository ID and canonical nonstd-lite/expected-lite name. Record the
unchanged pinned commit. build-text-proof.json, core-source-proof.json and
submodule-build-trees-proof.json under artifacts/zeek-minimal-build-research bind
the local research. No compile/link/native parity/SBOM/re-scan pass is claimed;
the existing failed security gate remains open.

## Remaining scope

This exercises an API interruption during a real transaction, not a database
server restart, disk loss, network partition, native capture or production
deployment. Zeek image remediation MG-107/064, remaining MG-099/031/033/037
database/native lifecycle, independent/remote CI/fresh-machine/managed recovery
and all retained P1/P2 work remain. External AI is disabled; no provider key or
other-repository credential is read or used. No image pin or release gate changes.
