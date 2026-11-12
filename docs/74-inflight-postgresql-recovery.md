# PostgreSQL loss during uncommitted ingestion

Status: scoped in-flight and committed crash acceptance verified afterbf94d21.
Issues MG-031/033/037/093/099,
FR-004/005/006/014/016/018/019 and R-007/022/027. Preserve
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[committed-state recovery](73-postgresql-crash-recovery.md) and the full
[roadmap](28-implementation-roadmap.md). No release or complete-sprint claim.

## Planned increment and gates

Extend the existing owned PostgreSQL/process lab. In NET-001/NET-003 journeys,
observe the actual API transaction blocked on receipt insertion after event
writes, then kill only the uniquely labelled test database. Keep the installed
API alive. Let the actual CLI exhaust its bounded transient retry and report a
safe failure with the original pending batch/checkpoint retained. Do not kill
the CLI before observing its non-success outcome or manufacture an ACK.

Invalidate only the test observer's now-dead lock connection through the
installed SQLAlchemy Session API; this is not an application rollback substitute.
Restart the same database/volume/endpoint/credential. Verify zero committed
events/batches/receipts/event jobs/source-clock advance and an unchanged valid
audit head. Keep the same API/user session; wait for the real persisted forwarder
backoff rather than changing its clock/state. Retry the exact original batch,
then retain all worker lease, rule/evidence, human workflow, committed DB crash,
replay and foreign-tenant checks from the earlier journey.

No production/schema/dependency/rule/provider change is planned unless the real
failure experiment exposes a defect. Existing databases/services/credentials
remain untouched. Run the four native committed/in-flight combinations and
relevant shared Linux regressions, static checks and source scan. Record actual
failures/results, cleanup and remaining MG-099 disk/long-outage/native/release
and full retained P1/P2 work before a checkpoint commit. AI stays disabled.

## Implementation and actual results

Only the shared test journey and its database parameterization change. Retain
the two committed-state cases and add two in-flight cases, without copying the
installed-process scenario. Inspect the installed SQLAlchemy2.1.8 public
Session.invalidate implementation before discarding the dead observer socket.
The API uses its normal application pool, transaction/error handling and test
runtime configuration. No application rollback hook, clock/retry override or provider
call is introduced. A101-column literal fails the initial lint check; wrap only
that expected-output constant before running the actual fault gate.

Native96240 exits0:all four cases pass in778.93s. Log/proof:
inflight-database-native-28f7010b7ab549db9ca26190def9c7b0. Exact three source
hashes remain unchanged throughout. The two in-flight cases observe the actual
blocked receipt INSERT and kill the owned PostgreSQL process. Actual CLI exits1
with only the safe service-unavailable/transport-unknown outcome and retained
checkpoint; it does not report success. Original batch key, entries, zero offset
and absent completion remain. After the same DB/volume/port/credential restarts,
zero events/batches/receipts/event jobs/source clock and the exact original
valid audit head prove no partial admission. The same installed API and user
session recover. Respect the actual persisted backoff, then retry the original
batch, complete every rule task and preserve deterministic evidence.

All four cases retain the real worker lease/fence/expiry checks, human status/
version, another database crash after commitment, same API/worker recovery,
actual CLI replay and foreign-tenant denials. All owned children, containers
and persistent volumes are removed. Existing developer/shared test databases
and credentials are not reset, migrated, reseeded or recreated.

Linux7910 exits0:75 relevant existing process/forwarder/scenario/cleanup cases
pass in244.10s. Image
sha256:4040323425d5a2f60080bc52d2d8bebf38a81114d66f519c2b27dd17e0066e0b.
Four exact source hashes are verified inside the nonroot/read-only/capability-
free runner before execution; owned runner removed. This covers the legacy
API-crash branch/shared helper on Linux. The new Docker-controlled database
fault combinations run on native Windows, not inside this regression image.

Full Ruff lint/format passes224 files; strict typing passes127 sources. Scoped
collection has six process cases; full collection1158 functional plus2 capacity
is not a complete backend execution. Source scan37111 exits0:552 text files,
zero findings, separate durable inflight-database-source-scan.log/json. All13
doctor/toolchain/API/readiness/web checks pass. Locks, migrations, contracts,
fixtures, runtime/CI pins, production retry policies and worker leases are
unchanged. These results are scoped acceptance, not production assurance.

## Remaining work

MG-099 still needs longer outage, disk/resource failure and remaining native/live
lifecycle coverage. No new complete backend/browser/build/capacity/locked-
dependency scan or remote CI result is claimed. Zeek image/full SBOM/locked
recipe, independent/managed recovery/release, optional AI and every retained
P1/P2 feature remain required. Gemini stays reserved and disabled; no key is
used or provider request made. The full application goal remains active.
