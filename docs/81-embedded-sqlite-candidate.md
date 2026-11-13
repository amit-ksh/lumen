# Embedded SQLite source candidate and compiler assessment

Status: scoped candidate qualification verified after 5095fa5 on 13 November
2026. Issues MG-030/060/064/065/107, TH-013 and R-029.
Preserve the complete [roadmap](28-implementation-roadmap.md),
[prior embedded build](72-minimal-zeek-source-candidate.md) and
[current candidate](80-cares-source-remediation.md). No release/promotion claim.

## Increment and evidence gate

Assess the retained sqlite3ColumnSetColl compiler warning and an updated official
SQLite3.54.1 amalgamation. Verify the publisher's archive and sqlite3.c SHA3-256
and source ID before compilation. Acquire only the documented compiler bundle,
validate its exact allowed C/header entries, reject paths/links/oversized/binary
content, and keep source/test fixtures separate. No upstream database/capture,
packet payload, provider credential or clinical data is used.

First reproduce warning behavior with fatal-warning compilation using the same
pinned local compiler. Compare the unchanged upstream source candidate without
hand-editing generated amalgamation or suppressing warnings. Preserve extension
loading omission/thread safety and qualify synthetic in-memory SQL, collation,
transactions, errors and bounded private storage as applicable. Any Zeek/Broker
integration must update both embedded copies, preserve their public interfaces,
and pass strict header/analyzer/startup controls before a candidate can be accepted.
Keep active runtime/CI/fixture pins unchanged; full component/SBOM/recipe and
independent release work remain required.

The [publisher changelog](https://sqlite.org/changes.html) explicitly says the
existing3.51.3 already fixes the WAL-reset issue. Do not infer an unfixed old
branch vulnerability merely from that fix also appearing in later release notes.
The proposed update is an evaluated compiler/component candidate, not evidence
that the existing application or this 64-bit build has a new confirmed exploit.

## Source and compiler results

The [official compiler bundle](https://sqlite.org/download.html),
sqlite-amalgamation-3540100.zip, is 2,990,966 bytes. Its published SHA3-256 and
sqlite3.c SHA3/source ID match. Its exact five entries are its directory and
sqlite3.c, sqlite3.h, sqlite3ext.h and shell.c. Validate bounded sizes, paths,
types, encryption flags, CRC and UTF-8/control bytes before writing sources.
No full source/test, database, capture or precompiled binary archive is acquired.
Generated amalgamation remains byte-identical to the publisher. The
[generated review](../infra/zeek/sqlite-source-candidate-review.json) binds actual
source/build/native/package/compiler-command/scan evidence and component identity;
regenerate it from those inputs rather than manually editing it.

Pinned compiler image 9e1cd59e uses GCC 14.2.0. Old 3.51.3 fails the retained
sqlite3ColumnSetColl/inlined strlen stringop-overread diagnostic with
-O3 -DNDEBUG -fPIC -Werror, THREADSAFE=1 and OMIT_LOAD_EXTENSION. Unmodified
3.54.1 passes the same offline compilation. No generated source patch or warning
suppression is used. This does not prove an exploitable old-source defect.
Upstream also says the separate 3.54.1 overflow fix affects 32-bit builds;
this 64-bit build is not affected by that particular issue.

## Native and both embedded copies

The [C regression](../tests/sqlite_regression.c) checks exact version/header/
source ID, thread-safety options, extension omission, prepared text/64-bit integer/
double/NULL/blob values including embedded NUL, SQL metacharacters as bound data,
reset, collation/unique constraints, rollback, invalid SQL and rejected extension
loading. Two-handle synthetic WAL checks cover busy writer rejection, read-snapshot
isolation, commit/rollback visibility, checkpoint, integrity, close/reopen and
read-only write rejection. One fixed private file is bounded to 128 pages in a
fresh 16 MiB tmpfs. No existing host or application database is opened. Actual
NDEBUG compilation rejects disabled assertions. Standalone, rebuilt Broker and
final Ubuntu-packaged Broker executions pass. All 273 prior public SQLite exports
remain, with 277 current exports. Separately compare every defined Broker export:
all 16,717 prior symbols remain, with 16,721 current symbols. The four additions
are SQLite APIs; this symbol check alone is not complete binary ABI assurance.

The first nm observer exceeds its two-MiB output guard after native execution;
that lost native result is not claimed. The final retained run verifies current
C source and filters SQLite names inside the container while retaining the full
symbol-output digest/size. Both embedded copies rebuild offline with two compiler
jobs. Actual image source hashes and generated Ninja commands confirm exact
publisher C/header bytes, THREADSAFE=1, OMIT_LOAD_EXTENSION and fatal C warnings
without -Wno-error override. This is not a claim that every C++ warning is fixed.

The [actual-core probe](../tests/sqlite_regression.zeek) queries SQLite through
Zeek's real input reader. Initial build-stage probes stop before SQL on
inconsistent installed/staged Spicy/IGMP scripts; preserve them as environment
failures. Package new binaries onto the qualified runtime with its existing
IGMP guard. That real probe fails specifically with version=3.54.1, threads=T,
omitted=F. Add the omission compiler definition to core and rebuild, leaving C
unchanged. Final probe exits zero and confirms exact source ID and both options.
Its explicit terminate emits only the exact normal diagnostic "received
termination signal". Correct the initial observer's empty-stderr expectation
and verify the saved successful run/hash without relabeling a failed program.
The review generator also first confuses total analyzer inventory with allowed
entries; inspect the full inventory and require exact prior equality plus 11
allowed entries before generation.

## Runtime and security evidence

Final local candidate is
sha256:adc1481d542138ad235d74ba28894ba6b96985aee46749595f3bd00a23a0f6cf,
tag mediguard-zeek:checkpoint81-sqlite-final, based on checkpoint80. Only
Zeek/Broker binaries and SQLite provenance are overlaid. All 93 package records,
including one residual configuration record, retain previous versions. Build-info
records both embedded updates and unchanged disabled Node/Spicy features.
Qualification matches all three runtime binary hashes to final staging; BinPAC
is unchanged. Four constructed header-only replays, the full unchanged analyzer
inventory with 11 allowed entries, fresh-UID controls and three negative startup
controls pass. Generated captures are removed. No payload, DNS query, interface,
arbitrary capture or provider operation is used.

Paired Trivy 0.76.1 execution reports zero distribution-selected HIGH/CRITICAL
in both images using the same database, updated 12 November 2026 at 07:01:33 UTC.
The full CycloneDX 1.7 report retains 105 components and 13 findings, including
four CVEs rated HIGH by other vendors: CVE-2026-6244, CVE-2026-6554,
CVE-2026-78408 and CVE-2026-9538. No severity-source switch, ignore rule or waiver
is added. Automatic scanning does not detect embedded SQLite. The generated
review supplies its version/source/purl/binary-location record supported by actual
core/Broker probes, supplementing rather than completing the embedded SBOM.

Local artifacts retain checkpoint81-* proofs/logs, source context
sqlite-source-783b5d06e9fe47fba54fd0eec386835a, parity directory
zeek-sqlite-parity-afead97ca12046c2b2480fe9bb3fa40c and scan directory
zeek-security-scan-22744c429256457487bd5c0f7e4156ce. These are local evidence,
not a published image or maintained fresh-machine build.

## Actual commands and continuation

Ignored checkpoint81 acquisition/build/native/integration/package/probe/
qualification/paired-scan drivers run against verified immutable images.
Standalone native 2d1543dd, embedded Broker df312e58 and packaged probe 5074e998
execute the maintained C assertions. Actual core red/green runtime images are
4e67b95b/adc1481d. Generated commands and actual image files bind source identity.
Existing `pytest tests/test_zeek_profile.py -q` passes eight cases in 0.30s;
`scripts/doctor.py --services` passes all 13 checks. Final source/link/inventory
and staged checks are recorded in the implementation handoff.

To rerun the already-built local core probe from the repository root:

```powershell
$sqliteProfile = (Resolve-Path -LiteralPath 'tests/sqlite_regression.zeek').Path
docker run --rm --network none --read-only --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 512m --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 --mount "type=bind,source=$sqliteProfile,target=/probe.zeek,readonly" --entrypoint /bin/sh sha256:adc1481d542138ad235d74ba28894ba6b96985aee46749595f3bd00a23a0f6cf -c ': > /tmp/mediguard-probe.sqlite; cd /tmp; exec /usr/local/zeek/bin/zeek -b /probe.zeek'
```

Require exit zero, one success line and only the exact normal termination
diagnostic above. This requires the existing local image and does not install
or promote it. No application/API/schema/lock/runtime-pin changes occur. Full
backend/browser/resource/build acceptance remains checkpoint79, not a newly
claimed whole-app execution. Next MG-107/064/065: remaining component/compiler
assessment, complete embedded SBOM, maintained locked source recipe and remote/
fresh-machine/independent release gates. MG-099 broader resilience/native/live
work and every retained P1/P2 implementation commitment remain required. The
full goal stays active; no push/deploy or image promotion occurs.
