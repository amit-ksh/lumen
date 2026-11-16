# Checkpoint102: PostgreSQL security maintenance

Status: locally qualified and developer upgrade complete. The final acceptance
section supersedes historical in-progress/interruption labels below. No runtime
release or full application acceptance is claimed.

MG-002/064/067/099 and MG-108/P0; NFR-001/004/005/009/010/012.
Preserve [ADR-0011](adr/ADR-0011-development-and-session-topology.md),
[backup/restore](63-local-backup-and-restore.md),
[outage qualification](101-prolonged-postgresql-outage.md) and the full
[retained roadmap](28-implementation-roadmap.md).

## New evidence and priority ruling

The [official18.7 release notes](https://www.postgresql.org/docs/18/release-18-7.html)
report a2026-11-12 security/maintenance release after the pinned18.6, with
index-corruption/reindex and incremental-backup cautions. A major-version18 dump/
restore is not required. Do not infer that any particular issue was exploited in
this synthetic lab or that an image containing the fixes has no other findings.

Ruling: qualify the published database security patch before MG-070 implementation
- it is new material evidence for the critical runtime - AI work and every retained
feature remain required. The AI bundle design is not discarded or replaced by a
smaller goal. External AI and credential use stay disabled.

## Fixed candidate and direct operational path

Official index sha256:2ea8630df176ad090ec92136dee850397c5af8781e4bcf2e4162593691c61bbc,
Linux amd64 manifest sha256:c7fedce47eff6a78cb35dad6b627f0d684107f75ab15c0870e40c093766ba452.
Registry metadata records18.7 and the official source revision; retain its exact
receipt. Pin compose developer/test and CI to the same official image digest;
keep the recovery fixture's strict expected patch identity aligned.

Use the simplest direct maintenance path, with existing Docker, PostgreSQL tools,
private-file helpers and same-user DPAPI backup, not a new backup service or policy
framework. First reproduce the unpatched actual server version in a native test.
Pull/inspect the exact image; verify binary version. Rehearse logical restore and
physical minor upgrade with an owned disposable volume/container, compare all
source rows before any validation writes, rebuild/check indexes and inspect the
application schema/audit. Keep source developer services/data intact during this
qualification. Exercise the complete backend, native recovery and browser gates
and retain actual results; scan the candidate with explicit remaining findings.

Before actual developer maintenance, stop only revalidated owned API/worker tasks,
make a fresh encrypted consistent backup and record all application rows, revision,
extensions, volume identity and configured private-file hashes. Upgrade only the
existing project's database container with the same named volume, never reset,
reseed, clean or drop user data. Rebuild/check application indexes and refresh a
collation version only if actual evidence requires it. Compare every original row
and role/authority behavior; restore the same API/worker/origin and verify actual
readiness. Preserve the original image and encrypted recovery archive. If a check
fails, retain evidence and recover through the verified direct backup/volume path.

Existing test DB is disposable tmpfs but must have no active test owners before
its service image changes. Do not interrupt an active runner or unrelated apps.
No schema migration, application feature reduction, runtime telemetry/capture,
provider egress, global credentials, push or deployment is authorized by this
maintenance. All original release and independent/fresh-machine gates remain.

## Implementation plan

See [task plan](superpowers/plans/2026-11-15-postgresql-security-update.md).
Observed actions/results and next issue IDs will be appended here; collection,
manifest metadata and a successful pull alone are not runtime acceptance.

## Observed qualification so far

The actual native runtime test fails against180006 (exit1,6.65s), then passes
against180007 (5.01s) after replacing only the verified idle test tmpfs service.
Before replacement there are zero owned schemas and zero other client sessions.
Developer/test/CI and the recovery fixture now use the exact18.7 pin. The old
source developer container/volume are preserved. Native image version reports
18.7 (Debian18.7-1.pgdg13+2). Ruff and format checks pass; the complete backend/
PostgreSQL suite is running, not yet accepted.

A source read-only repeatable-read exported snapshot covers52 tables/520 rows at
0020_note_formats, including every original credential/session/evidence/workflow/
audit row, plus sequence/index/extension state. Only DPAPI CurrentUser ciphertext
is written in a new ignored directory under verified private ACLs. The278907-byte
custom archive passes decryption/hash roundtrip and modified ciphertext rejection.
This same-user local archive is not off-host or key-loss disaster recovery.

The final owned rehearsal restores18.6, verifies exact state, then replaces only
its container with18.7 using the same uniquely labelled volume. All52 tables/520
rows match before and after REINDEX SCHEMA public; every index is valid/ready.
pg_amcheck with parent/root/heap checks passes for supported relation types.
Collation stored/actual versions both2.41, so no refresh is performed. Alembic
reports no drift and the restored tenant audit chain verifies. Actual restored
admin/analyst/viewer login, approved reads, role-denied settings/raw events and
logout checks pass; audit verifies after these clone-only writes. Final rehearsal
10.93s, owned container/volume removed. No source developer data or service changes.

Retain operational setup failures: the first test-service script lacked its repo
import path, then stopped at an incorrect assumption that Docker lists Compose
tmpfs under Mounts. Inspection shows empty Mounts and the exact HostConfig.Tmpfs
entry; the guard is corrected before mutation. An initial backup attempt stops
because the application's audit verifier requests FOR SHARE in a read-only
transaction. The source snapshot remains read-only; the exact restored snapshot
uses the existing locked verifier. No product query or authorization is weakened.

Receipts: checkpoint102-runtime-red.*, runtime-green.*, test-service.json,
postgres-registry.json, postgres-image.json, rehearsal-backup.json and
upgrade-rehearsal.json under ignored artifacts. Candidate scanner/SBOM, complete
regression/capacity/browser, fresh quiesced backup and actual developer upgrade
remain pending. These partial results close no release gate or full goal.

## Image security results and local-maintenance ruling

Pinned Trivy0.76.1 runs against only public image archives, with no project data,
credentials or Docker socket mounted. The vulnerability database is updated
2026-11-15T01:07:39Z and SHA25638f5925b...; both image scans and CycloneDX use this
same snapshot. Candidate scan/SBOM154.04s; paired baseline scan53.07s.

| Severity | Existing18.6 | Candidate18.7 |
|---|---:|---:|
| Unknown | 11 | 11 |
| Low | 144 | 154 |
| Medium | 189 | 191 |
| High | 149 | 149 |
| Critical | 2 | 2 |

The candidate has507 package findings/219 unique IDs. Its CycloneDX report has
154 components and219 vulnerability entries. Two apt/libapt package findings are
removed;14 systemd/libsystemd-shared package findings are added, including two
HIGH entries. Equal high/critical totals do not mean equal components or that
all earlier findings are resolved. Preserve every report and hash under
checkpoint102-postgres-scan*, paired-scan.json and triage.json.

Critical findings: CVE-2026-6653 in libxml2
2.12.7+dfsg+really2.9.14-2.1+deb13u3; CVE-2025-68121 in the Go1.24.6 standard library
of /usr/local/bin/gosu1.19. Native inspection confirms PostgreSQL links libxml2
and enables XML. [Debian's tracker](https://security-tracker.debian.org/tracker/CVE-2026-6653)
retains the trixie package as vulnerable, with a different distribution urgency
assessment. [Go's advisory](https://pkg.go.dev/vuln/GO-2026-4337) documents the
crypto/tls issue and corrected Go versions. These observations do not establish
application reachability, exploitation or a not-affected disposition. No hostile
payload or exploit test is run. Scanner absence of PostgreSQL-package findings
is not proof that its complete source/component vulnerabilities are covered.

Ruling: complete the upstream18.7 patch qualification and data-preserving update
for the existing loopback synthetic developer lab, retaining every image finding
and the old encrypted recovery material. This is local maintenance, not runtime
release approval or a waiver. MG-109/P0 owns database-image hardening/assessment
before any release; MG-108 covers patch/runtime/upgrade correctness. A failure in
functional/data-preservation checks prevents local promotion. Switching libc/base
families or deleting libraries to obtain a lower scan count is not an acceptable
shortcut. MG-107 and every original Zeek/production/independent gate also remain.

## Interrupted run and resumed qualification,16 November2026

The first complete backend attempt stops after615 progress dots, with no final
result or JUnit report. Its driver handle is missing, no matching native process
is live, and Docker Desktop is stopped at resumption. This is an interrupted run,
not a completed615-case suite or an accepted full gate. Preserve its original log
and497-file source ledger as checkpoint102-interrupted-20261115-*.

Start the existing Docker Desktop engine, inspect the exact source/test services,
and remove only the stopped UUID-labelled recovery lab after image/label/port/
volume ownership checks. Its container exits255 with no OOM flag. Start the same
existing18.7 test tmpfs service; preserve the source18.6 container and named volume.
Private3 hashes, original stash and every prior frozen source hash match. A fresh
full gate is required. The corrected one-off source ledger excludes the generated
CONTENTS.txt inventory from product-source fences; the interrupted ledger remains.

The whole-source secret scan completes672 files/zero findings in142.69s. Python
mypy passes4.59s. These are actual terminal results; interrupted functional output
is not promoted to acceptance. No developer maintenance or checkpoint commit yet.

## Fresh review and pre-promotion corrections

A single read-only fresh-context review corroborates the four minimal pin changes,
the actual runtime red/green and all496 frozen source hashes. It requires four
maintenance corrections before developer promotion: preserve a recoverable whole
cluster, compare fresh state with the original recorded source, prove a new
completed worker sweep and check both configured service ports before replacement.
No source defect or minor finding is reported. The reviewer does not judge pending
functional/capacity/browser/actual developer work as completed. Remote/independent
release, non-amd64 execution, runtime vulnerability reachability, Zeek capture,
provider enablement and all retained features remain separate acceptance gates.

Ruling: address all four findings before promotion. The one-off procedure compares
fresh container/volume, every table/sequence/extension/index and collation with the
original rehearsal plus post-interruption receipts; any drift stops before image
replacement, preserving newer data for investigation. Both loopback8000 and the
configured web3001 must be free. Fresh exclusive service logs must contain a fully
completed idle supported-rule sweep with zero failed/outstanding/unsupported work;
launcher liveness alone is insufficient. Recheck new child liveness after doctor.
On partial startup, stop only the actual new child process trees using the existing
owned-process helper, never stale PIDs or broad process names.

The fresh encrypted logical archive remains required. Additionally, while the
whole original cluster is cleanly stopped, make a separate UUID-labelled local
Docker-volume copy of its complete18 directory using native tar. Verify no
external tablespaces/symlinks, actual clean pg_control state, bounded size and
canonical byte/ownership/mode/mtime digest equality. Retain that copy offline.
[PostgreSQL's filesystem-backup guidance](https://www.postgresql.org/docs/18/backup-file.html)
requires a stopped whole cluster for this direct method. The copy preserves
cluster credential authority, original DB OIDs and physical indexes which the
logical archive alone does not cover. This second local copy is unencrypted in
the same Docker engine/host trust boundary, not an encrypted/off-host DR backup.
No source/reset/deletion or new backup framework is introduced.

On candidate startup/data/index/service validation failure, stop only this attempt's
new services, verify exact project container/volume, stop the DB, rename its18
subtree to a unique retained failed-candidate name, then copy the verified original
whole cluster back. No failed candidate is deleted. Use an ignored one-off Compose
override for the old exact image on the same named volume. Verify original row/
role/OID/schema/audit state before exposing it again; preserve logs, cold copy and
failed candidate. A recovered old DB is not a successful18.7 promotion. If recovery
itself fails, retain both copies and report the exact failure without resetting.

The operational guard checks pass9 checks in8.99s: unchanged receipts accepted;
changed container/volume/rows/collation rejected; actual occupied8000 and3001
rejected before mutation; incomplete/failed worker reports rejected; actual newly
launched child trees alone cleaned. No developer DB writes/provider/key use.
Receipts are checkpoint102-maintenance-guard-checks.*; actual full-cluster rollback
rehearsals and clean-shutdown results are recorded separately before promotion.

An initial owned rollback test proves failed boot recovers38.42s, then a second
lab restore fails during initialization. A fresh native probe reproduces the
socket-ready/TCP-unready condition and failed database query; TCP readiness plus
a successful database query resolves it. The one-off rehearsal wait now targets
TCP, matching the existing native recovery fixture. This is an operational test
setup correction, not a new product retry or weakened assertion. All owned probes
are removed and source developer data is preserved. Earlier partial receipts stay.

The second full backend attempt is interrupted with no final/JUnit and no live
matching driver. Preserve it as interrupted-20261116-*; progress dots are not an
accepted test result. A hidden native sequential qualification starts at
2026-11-16T11:55:00Z (launch25352, actual Python19888), with functional1437, then
capacity21, then native browser252; developer mutation is explicitly excluded.
Revalidate PID creation/command and actual receipts before any future operation.
No duplicate or automatic maintenance runner is started.

## Final pre-promotion recovery results

Both final cold-rollback scenarios pass with the actual clean pg_control guard:
failed18.7 boot26.98s; changed data/role validation30.55s. Each uniquely owned lab
starts from the verified original52-table/520-row logical snapshot, captures the
whole cleanly stopped cluster, and verifies exact cold-copy byte/metadata digests.
One boot intentionally fails and application readiness returns503. The other
candidate intentionally adds a table/row and a cluster role; schema readiness can
remain200 but exact snapshot/authority checks reject the change. This explicitly
proves that readiness alone is insufficient for promotion.

Both recover on the old exact image and original lab volume. Before any validation
writes, every original row/index/extension/sequence, cluster role digest and DB OID
matches; model drift is absent and audit verifies. All three restored role login/
read/denial/logout journeys pass. The offline recovery copy stays unchanged, and
the failed candidate subtree is preserved with its own digest during verification.
Afterward only those owned lab containers/volumes are removed. Developer source
container/volume remain unchanged. Receipts: checkpoint102-cold-rollback-{failed_
boot,failed_validation,rehearsal}.json; retain all earlier partial/precontrol runs.

All four fresh-review findings are locally addressed in the prepared procedure.
This is not actual developer promotion: full functional/capacity/browser acceptance,
fresh quiesced logical/cold backups, controlled upgrade and restarted service/
worker proof remain required before the checkpoint commit. Source/image release
risks, managed/off-host recovery and every retained feature remain open.

## Refreshed locked dependency audits

The existing hash-locked Python export and pip-audit commands pass against74
third-party packages with zero reported advisories in9.13s. The pinned pnpm
public-advisory check passes all536 web dependencies with zero reported advisories
in1.48s. No lockfile/dependency change, provider access or source-byte change.
The standard hash-required audit emits redundant-no-deps guidance; it still
checks the complete exported hash-locked graph and reports no known findings.
These ecosystem reports do not resolve the separate507 database-image package
findings, source-component coverage, independent review or other release risks.
Receipts: checkpoint102-python-audit.*, web-audit.* and private-free requirements
export under ignored artifacts. All496 frozen product inputs still match.

## Independent next-feature finding during the frozen gate

The next local evidence contract is built only in ignored scratch while the496
maintenance source inputs remain frozen. Its final69 unit cases and typed bounded
maximum sample pass; it is not an active API/provider. Inspecting the authoritative
NET-003 support query corrects an interim mixed-port assumption and exposes existing
selected-read MG-110/R-032: four actual owned-schema HTTP/PostgreSQL corruption
cases return200 rather than503 for original port/policy contradictions. The
ordinary detector's predicate is unchanged and correct; no developer rows change.

A minimal shared-read candidate then passes all21 existing/new native API/read
cases, JUnit clean and no assertion-rewrite warning, in its own process only.
Installed source still matches the frozen baseline. MG-110 is the next immediate
code correction after this maintenance checkpoint, before MG-070 activation.
Do not count isolated code or the current regression against the original source
as acceptance of that still-uninstalled fix. R-032, image/independent release and
all retained application commitments remain open. Details and exact receipts live
in implementation state and checkpoint103-* ignored artifacts.

## Terminal backend and failed capacity qualification

The hidden native runner now ends after capacity, not during the backend. The
complete backend passes1437 tests/4 deselected, zero JUnit failures/errors/skips,
5890.91s pytest/5939.15s driver. All496 frozen app hashes match. Capacity records
19 passes/two failures in149.34s pytest/157.77s driver. The two pipeline rates
19.9556608273 and19.2335781591 records/s miss the original20 target; ingestion
49.7857483116 and48.7146071611 passes. Both data/replay/completion/audit checks pass
before the throughput assert. The later five-second assert is not reached; the
observed latency upper-bound maxima are4.064944137 and4.008408613s. Browser has
not run, and the developer database remains on its original18.6 image/volume.

The first capacity receipt's false owned_cleanup is a one-off harness defect:
Docker emits lowercase "no such object", while the original guard expects "No
such". A subsequent actual inspect confirms that exact owned container is absent.
Keep the original failed log/receipt and separate absence proof. Future checks
accept only the exact absent-name diagnostic and empty/empty-array stdout.

Ruling: diagnose before promotion, without reducing tests or budgets. The shared
server has zero other clients, one test schema and zero dead catalogue tuples,
so accumulated catalogue bloat is not established. Run the same frozen capacity
image and complete21-case profile sequentially on fresh uniquely owned18.6 and
18.7 tmpfs labs with the same defaults; record both failures and successes. A
passing rerun alone does not establish a database-patch or contention root cause.
The first direct script launch failed repository imports before any lab/test;
launching through runpy from the repository preserves the correct import context.

The separately staged local evidence candidate now has102 passing offline units,
including explicit projections, purpose-separated HMAC and scope/kind collisions.
These ignored next-increment files do not alter the maintenance source or count
as an installed feature. Native MG-110 acceptance still follows this checkpoint.

## Fresh paired capacity results and gate ruling

The complete identical21-case image/profile passes on both new tmpfs labs, with
all original assertions and no concurrent heavy checks:18.6 passes143.05s pytest/
153.08s driver,21.071/20.518 pipeline records/s and4.078/4.407s maximum bounds;
18.7 passes139.86s pytest/150.61s driver,21.047/21.952 records/s and4.407/3.969s
maximum bounds. Both verify actual server patch/role/database, correctness/replay/
completion/audit, all17 catalogue and two disk-full cases, unchanged496 source
hashes and removal of only the unique owned test containers. No settings or
worker/batch/pending/polling/target changes. Receipts: checkpoint102-capacity-
fresh-{186,187}.{json,log}, paired.json; the original shared failure is retained.

Ruling: use the complete fresh18.7 profile as the scoped candidate capacity gate,
with the original failed shared run explicitly retained under MG-099. This paired
comparison does not reproduce a consistent minor-patch regression or identify
the original slowdown. It does not establish sustained/saturation/production
capacity or waive load/resilience work. Browser and developer qualification now
consume the fresh187 receipt directly; no failed receipt is rewritten as passed.
If the unresolved shared variation affects real operation, MG-099 must establish
its cause and robust capacity margin before runtime release. No source fix or
threshold reduction is justified by the current observations. Browser252 remains
next; no developer promotion yet.

The separately staged evidence composer now passes119 offline units, including
17 full assembly/privacy/truncation/duplicate-integrity cases;147-source typing,
10-file lint/format and zero secrets pass. All496 maintenance app bytes remain
unchanged. Three native HTTP DTO-to-composer role cases are prepared, not run;
this does not install a provider, endpoint or MG-110 fix. Preserve the initial
invalid dummy-cursor fixture result and two actual duplicate-integrity reds.

## Final local acceptance,16 November2026

The actual developer upgrade completes33.40s on the original named volume,
without reset/reseed/migration. Before writers restart, all52 tables/520 original
rows, sequences,188 indexes, extensions, schema0020, database OID, cluster role
digest and collation2.41 match the original saved state. REINDEX and supported
pg_amcheck pass, model drift is absent and audit verifies. Actual version180007
and official digest2ea8630d are confirmed in container0f16b1ae... . Fresh logical
backup is same-user DPAPI ciphertext. The clean pg_control-verified full-cluster
copy retains71,085,409 bytes at mg-pg-cold-05458e966e50404992a386ecad76ddc1, with
an unchanged complete fingerprint; keep it and the old image. This local Docker
cold copy is unencrypted and is not managed/off-host disaster recovery.

All13 actual doctor checks pass after restarting only the configured API/worker/
web3001. A newly completed worker sweep has zero unsupported/outstanding/failed
work and the complete coverage footer; liveness is verified after doctor. The
three private files and original stash are unchanged. Receipt: checkpoint102-
developer-upgrade.json and exclusive restored service/doctor logs for token
05458e966e50404992a386ecad76ddc1. Failure rollback rehearsals and all four fresh
review fixes remain recorded above; no actual developer rollback was needed.

Complete current-source gates:1437 native backend tests/4 deselected, clean
JUnit5890.91s pytest/5939.15s driver;252 desktop/mobile cases, zero retries and
owned cleanup1086.75s;309 clients, frontend lint133.31s/type22.73s/format14.60s/
production build53.62s and76/67 contract drift checks. The runner stops once while
printing a successful typecheck's Unicode checkmark through cp1252; preserve that
runner-only failure and both passing completed results, then resume the remaining
three checks. No assertion is weakened. All496 frozen app bytes still match.
Fresh18.7 capacity21/21 and all baseline/failure limitations are recorded above.

MG-108 local patch/runtime/data-preservation scope is qualified. Full image
hardening MG-109/R-031, unproven shared load variation MG-099, Zeek/source/image
risks, independent/non-amd64/remote-CI/fresh-machine/off-host/live/provider gates
and all retained application features remain open. Never infer a zero-finding
runtime, compliance or clinical-safety guarantee from this local checkpoint.
Next installed-source work is the confirmed shared-read MG-110 correction,
then the complete bounded local evidence bundle MG-070 and every retained feature.

The pending next-feature native composition run is now terminal: all three role
cases pass20.00s pytest/24.97s driver, clean JUnit, with actual approved HTTP/
PostgreSQL network/NET-003/sensor/empty/mixed manual DTOs, no audit mutation and
viewer raw-event denial retained. All496 maintenance source inputs are unchanged.
This proves local assembly of approved reads, not a new endpoint, atomic bundle
read, installed MG-110 fix or provider enablement. Keep the real missing-route red.
