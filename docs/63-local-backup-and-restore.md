# Local encrypted backup and restore rehearsal

[Checkpoint c020](c020-offhost-backup-dr-lab.md) and the [DR runbook](dr-runbook-lab.md) automate this procedure as `mg backup-offhost` and `mg restore-drill` with an off-database-volume object-lock bucket and measured local timings (local lab only; not an agreed RPO/RTO).
[Checkpoint217](217-schema0044-upgrade-rehearsal.md) verifies combined schema 0030-to-0044 upgrade, exact rollback, format 11 progress and format 16 combined recovery from owned encrypted logical archives.

[Checkpoint196](196-configuration-approval-recovery.md) adds pre-approval and approved schema 0039 configuration recovery. Direct comparison and portable format 12 require the original receipt, audit, publication, successor and policy.

[Checkpoint183](183-positive-expiry-recovery.md) rehearses local encrypted before- and after-approval archives for schema 0035. Format 9 and direct recovery verify exact approvals, retained evidence and replay fences. The older archive is refused. Managed recovery and physical evidence removal remain separate.

[Checkpoint172](172-volume-upgrade-rehearsal.md) adds the protected schema 0030-to-0032 developer-clone rehearsal. Historical rows/schema survive, an empty downgrade restores the original state, and approved history atomically prevents rollback even after the current limit is disabled. A second encrypted restore retains that guard. Differing deparsed CHECK text is reparsed on temporary clone tables before exact comparison. Shared promotion requires its own fresh protected backup.

[Checkpoint171](171-encrypted-volume-restore.md) extends this procedure with a real schema 0032 volume restore. It verifies exact policy/counter/history data, native retirement, direct/portable tamper refusal, restored roles and pg_amcheck in fresh owned test databases. The user-approved shared developer promotion remains schema 0030 as recorded in [checkpoint164](164-investigation-retirement-local-promotion.md). These are local logical-archive rehearsals; managed/off-host recovery and agreed RPO/RTO remain open.

Status: locally verified checkpoint63, based on **308caef**. MG-067/NFR-009 and the
minimum local P0 release gate.
This does not complete managed/off-site backup, secret recovery, pilot DR or
agreed RPO/RTO. Preserve all retained features and existing release gates.

Use the release-review/environment skills. Read AGENTS, threat/privacy/risk,
test/operations/release/quality-gate docs and current code/reports first. The
confirmed MG-061 mutation-wait defect is separately corrected under checkpoint62;
the pinned Zeek image findings and rejected payload probe remain open gates.

## Direct rehearsal

1. Verify the existing source is the explicitly enabled synthetic developer lab,
   loopback5432 `mediguard_dev`, the exact approved source revision recorded in
   [implementation state](implementation-state.md), and valid seed marker.
   State that expected revision explicitly in the rehearsal before any operation;
   historical checkpoint63 used schema0018. Verify
   the separate disposable test server on55432 and its own credentials from this
   repository. Preserve both existing databases, services and volumes.
2. Open a read-only repeatable-read source transaction, export its snapshot, and
   record table counts plus canonical row digests. Use PostgreSQL18 `pg_dump -Fc`
   against that snapshot. Keep the archive in memory; no plaintext dump file.
3. Protect the archive using Windows DPAPI CurrentUser and the existing bounded
   private-file/ACL utilities. Store only the encrypted archive under a new
   ignored private artifact directory. Verify decrypt/hash roundtrip and reject
   corrupted ciphertext. This is same-user local protection, not off-host DR.
4. Create a fresh UUID-named database on the existing test server, from template0.
   Restore without source owners/ACLs using `pg_restore --single-transaction`
   and explicit error handling. Never use clean/create/force against an existing
   database. Restore original schema/data/constraints/indexes, not cluster roles.
5. Before any validation writes, compare every table/count/digest to the exported
   snapshot, verify revision/model drift and each tenant audit chain. Then use
   the real application against only that new database for all-role login,
   approved inventory/summary/investigation/settings reads and raw-event denial.
   Repository-local synthetic secrets stay out of logs, reports and URLs.
6. Close the clone app/connections, drop only the exact database created by this
   run, and verify absence. Preserve existing source/test databases and private
   delivery bundle. Keep the encrypted archive privately for local rehearsal;
   report aggregate facts, versions, hashes, elapsed times and cleanup only.

The logical archive includes application schema, records, credential hashes,
sessions, evidence, workflow and audit data. It excludes PostgreSQL cluster
roles/tablespaces, `.env`, the private seed delivery, external files and managed
key material. Restored owners/ACLs are deliberately local test equivalents.
Actual secret-manager recovery, encrypted off-site storage/rotation, retention,
named operators, platform failure and RPO/RTO remain required before a pilot.

## Primary references checked

[PostgreSQL18 pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
documents consistent logical archives and exported snapshots. It covers one
database, not cluster globals or a production recovery strategy.
[pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html) documents
atomic restoration/error exit and owner/privilege handling. A trusted local
source is required because restore executes source-defined SQL.
[createdb](https://www.postgresql.org/docs/18/app-createdb.html) documents fresh
database/template selection. [Windows ProtectedData](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.protecteddata.protect?view=windowsdesktop-9.0)
and [CurrentUser scope](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.dataprotectionscope?view=windowsdesktop-9.0)
define the OS protection API and same-user decryption constraint. No new crypto
library, backup framework or provider credential is needed for this local check.

## Actual local evidence, 10 November 2026

The direct binary-pipe rehearsal passed, driver65885 terminal0,
`artifacts/restore-rehearsal.log` and `artifacts/restore-rehearsal-report.json`.
PostgreSQL client/server18.6, schema0018. The source connection was verified
read-only repeatable-read and shared its exported snapshot with pg_dump.
All **51 tables/514 rows**, including version, accounts/session/credential hashes,
source/event/rule/evidence/workflow/audit and workspace settings, match exact
canonical row digests before clone validation writes. Alembic reports no drift;
the restored tenant chain verifies, including after the clone's new auth actions.

Custom archive273755 bytes, DPAPI ciphertext273974 bytes. Only ciphertext was
written, to a new ignored directory with verified private ACLs. Decryption/hash
roundtrip passes; modified ciphertext is rejected. A half-truncated decrypted
archive returns an error under single-transaction restore and leaves zero
application tables. The valid archive then restores successfully into that same
fresh empty owned database. No clean/force/disable-triggers option was used.

Real application against the clone proves admin/analyst/viewer password login,
ready schema, inventory/summary/alerts/incidents/context reads, admin settings/
local audit verification and viewer raw-event denial. The source private delivery
bundle's digest is unchanged. The exact UUID-created clone is removed only after
ownership verification and closing connections; absence is checked. Existing
source/test databases, containers, volumes and source API/worker were preserved.

Observed dump0.553s/restore0.554s concern this tiny local snapshot under concurrent
browser regression, not an agreed RTO, full recovery time or production SLA.
DPAPI requires the same Windows user context; off-host/key-loss recovery is not
proved. A logical snapshot restores authority as of capture, so operational
recovery still needs current access review, session invalidation/credential
rotation and managed-key recovery before exposure. Those production decisions,
scheduled/off-site backups, retention and all broader MG-067/103 commitments stay
open. No application-control or data-collection boundary was expanded.

## Checkpoint scope and verification

Inspected the existing private-file helpers, repository-local environment and
source guards, current migration/models, API/test entry points, restore report,
operations/release requirements and threat/privacy/risk/traceability documents.
No application source, dependency, schema or generated contract changes here.
The direct rehearsal command and actual native tools produced the evidence
above; no new backup control plane or permanent operational script was added.
Checkpoint62's1109 backend/172 browser/246 client results, production build,
13 readiness checks and zero-finding secret scan remain applicable. They are
not rerun for these documentation-only changes. Source inventory is regenerated
from tracked paths and staged bytes checked before this checkpoint's commit.

Next: MG-031/093/099 repeated1000-record synthetic ingestion, deduplication and
measured pipeline latency/capacity, then the complete retained release/P1/P2
ledger. MG-067/103 managed recovery and all external gates remain open.

## Retention coverage before reopening

The operator keeps API and worker access offline on the reference and restore
candidate while checking a trusted current recovery point. Bring the candidate
to the supported schema offline. Provide the two distinct loopback DSNs
through the operator environment keys MEDIGUARD_RECOVERY_REFERENCE_URL and
MEDIGUARD_RECOVERY_CANDIDATE_URL, then run the checker from the repository root.

```powershell
.venv/Scripts/python.exe -m scripts.check_retention_recovery
```

A nonzero exit blocks retention recovery. If the candidate lacks an approved
fence, use a newer trusted backup or recover forward through a trusted
independent history before checking again. A zero exit proves fence coverage
against the selected reference snapshot and only at that observation point.
The normal readiness, access review, restore integrity and operator cutover
checks still apply. [Checkpoint126](126-retention-recovery-coverage.md)

## Retention verification without a surviving reference database

While the trusted reference is available and writers are stopped, set
MEDIGUARD_RECOVERY_REFERENCE_URL and MEDIGUARD_RECOVERY_RECORD_PATH. The record
path is a new absolute path in a private directory. Use an ignored path if it
is inside the repository. Capture the record with the existing recovery tool.

```powershell
.venv/Scripts/python.exe -m scripts.check_retention_recovery capture-record
```

Keep the file separately from the database archive. Preserve the returned
SHA-256 in a separate trusted handoff that identifies the current accepted
capture. The record contains sensitive retention metadata and needs private
custody. It has no database connection information.

When checking an offline candidate, set MEDIGUARD_RECOVERY_CANDIDATE_URL,
MEDIGUARD_RECOVERY_RECORD_PATH and MEDIGUARD_RECOVERY_RECORD_SHA256. Obtain the
fingerprint from that independently trusted handoff.

```powershell
.venv/Scripts/python.exe -m scripts.check_retention_recovery check-record
```

A failed check keeps the candidate offline. A successful check establishes
fence coverage and audit lineage through the selected record. Confirm that
the handoff accounts for any approvals accepted after capture before
reopening. Use the established access review and other cutover checks.
[Checkpoint127](127-retention-recovery-record.md)

## Browser-session cleanup receipts

On schema0023 the checker also compares browser-session receipt counts,
policy bindings and audit linkage. The report includes
`session_receipt_count`. The schema0023 checker wrote version 2, which
commits the receipt counts and digests independently of source fences.
A version 1 record is sufficient only with an exact capture-wide audit
match and zero session receipts. For a shorter prefix or an existing
receipt, use a trusted version 2 capture or the two-database comparison.
A missing or altered receipt blocks cutover.
[Checkpoint131](131-browser-session-receipt-recovery.md)

## Erased sensor proof material

On schema0024, the current checker captures version 3. It checks that
each credential erasure receipt covers the same retained credential IDs
with both proof fields cleared and that the corresponding audit and
policy agree. Successful output includes `credential_receipt_count` and
`credential_erasure_count`. Version 1 and 2 files only cover this
schema when the complete captured audit matches and there are zero
credential erasure receipts. To recover an approved erasure after a
base backup, recover forward through trusted archived WAL and verify
against a version 3 record before opening the application.
[Checkpoint135](135-revoked-sensor-proof-recovery.md) · [Developer promotion](138-revoked-sensor-proof-local-promotion.md)

## Erased historical heartbeat diagnostics

The schema0025 checker writes version 4. It compares the approved policy and
audit, exact receipt membership and retained heartbeat identity, clocks and
request digest. All five diagnostic fields must be absent on every marked row
and the heartbeat must satisfy the same finalized history protections as the
original approval. The success report adds `heartbeat_receipt_count` and
`heartbeat_erasure_count`. A version 1 through 3 file can prove this class
only with the full captured audit and zero heartbeat erasure receipts.
When an approval postdates the base archive, verify the restored WAL point
with a trusted version 4 record while application writers are offline.
[Checkpoint141](141-heartbeat-diagnostic-recovery.md)

## Erased private saved filters

The schema0026 checker captures version 5. [Local promotion](149-saved-filter-retention-local-promotion.md) Match the verifier to the
restored schema. Version 5 compares owner-scoped receipts, policy and audit,
marker membership and absence of the erased records. The CLI adds
`saved_filter_receipt_count` and `saved_filter_erasure_count`. Versions 1 through
4 can cover this class only with the full captured audit and zero saved-filter
expiry receipts. Use a separately trusted version 5 fingerprint to verify a
restore after saved-filter expiry. Keep application writers offline until all
recovery checks pass. [Checkpoint146](146-saved-filter-recovery.md)

## Investigation hold decisions

The developer schema0027 checker captures version 6. [Checkpoint154](154-investigation-hold-local-promotion.md) Capture a separate record
for the intended restore point after any new hold or explicit release. Keep
the file private and give the operator its SHA-256 through independent trusted
custody. Run `python -m scripts.check_retention_recovery check-record` against
the restored schema0027 clone with the configured loopback endpoint, private
record path and trusted digest. Keep the application writers offline during
verification.

Check `investigation_hold_count` for the total number of preserved revisions and
`active_investigation_hold_count` for the number of typed cases still held. An
older record from versions 1 through 5 needs the complete captured audit and
zero hold history. Restore an appropriate named WAL target if the base archive
predates either decision. An active-hold target cannot verify a later release
record. A mismatch leaves the restored instance offline. [Checkpoint151](151-investigation-hold-recovery.md) [Checkpoint153](153-schema0027-cutover-rehearsal.md) verifies the protected upgrade and early rollback on an owned restore of the developer snapshot.

## Recovering an approval after the base backup

Use a separately retained PostgreSQL write-ahead log archive when the base
backup predates a required approval. The portable recovery record identifies
the fence and audit history to verify before reopening. Missing archive
segments keep the restored instance offline. The named-target procedure and
actual local test are in [checkpoint128](128-retention-wal-recovery.md).
