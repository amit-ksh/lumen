# ADR-0036: Tenant head locks for independent worker writes

- Status: Accepted for the scoped worker implementation; local functional/browser/capacity/native evidence verified
- Date: 2026-11-10
- Extends: ADR-0009, ADR-0012, ADR-0024, ADR-0025, ADR-0026
- Issues: MG-091/093/099; no rule-version or product-boundary change

## Problem

Every completion originally held the tenant audit head FOR UPDATE, including
independent dispatch and negative NET-001/002 results. The first shared-lock
candidate allows independent evaluations concurrently but still blocks audited
admission. Actual HTTP duplicate admission returns503 while a negative worker
is held. More actors do not establish the original capacity target. Preserve all
failed measurements in [checkpoint65](../65-synthetic-pipeline-capacity.md).

## Decision

Use the least restrictive PostgreSQL mode that preserves each head invariant:

| Operation | Head lock | Required invariant |
|---|---|---|
| Audited mutation, positive/temporal/sensor consequence, direct audit append | NO KEY UPDATE | Writers remain mutually exclusive; protected reads cannot overlap writes |
| Authorization read and audit verification | SHARE | Authority and claimed audit end remain stable until transaction completion |
| Independent dispatch or conservatively hinted negative NET-001/002 v1 event | KEY SHARE | Head must exist; deletion/key changes cannot overlap completion |

Normal head updates change sequence/hash, never tenant_id, its sole key. Inspect
all head-lock sites and19 helper sites. Keep user/session/sensor/resource locks,
head-before-task order and statement/lock deadlines. Only the worker requests
key-only mode; requesting both write and key-only is an error. Audit append uses
the same non-key writer mode and refreshes its head instance before sequencing.
There is no lock upgrade, database-fact cache or client-provided lock choice.

Dispatch writes only its own committed job/task set. The negative hint selects
scalar facts bound to tenant/task and original event/source, with exact approved
peer or peer/global transport/port membership. It never preloads an unlocked ORM
lease object. Unknown/missing versions/kinds/data default to writer locking;
NET-003, finalization, sensor episodes and possible positive aggregation stay
writers. SQL structure alone may be cached; every scope is bound afresh.

The canonical evaluator remains authoritative: validate frozen specification,
original identity/baseline and exact predicate. Shared mode rejects unexpected
rule/kind before any temporal handler. A positive under a key-only hint raises
before evaluation/consequence/audit writes, rolls back and follows normal bounded
visible retry. Claim commit, opaque token/expiry/attempt fences, atomic result/
consequence/done commit, deterministic windows and human disposition remain.

## Read and temporal consistency

Events/monitoring do not project raw mutable task/evaluation counters. Matched
investigation evidence joins AlertMatch, which independent negative work cannot
create. Those positive/domain rows remain protected by writer-versus-reader
exclusion. A future projection of independent worker state needs its own coherent
statement/snapshot review; do not infer a stable multi-query view from KEY SHARE.

Dispatch creates tasks and changes its outbox status atomically. Finalization
readiness cannot observe dispatched event work without its tasks. Admission and
NET-003/finalization remain mutually exclusive writers, so new admissions cannot
change their source-clock/dependency view during completion. Sensor and positive
aggregation retain existing serialization. These are same-agent review findings,
not independent assurance; retain actual regressions.

## Actual evidence and remaining acceptance

Two-worker negative barrier reproduces serialization (5.20s), then passes2.59s.
False-positive hint rollback, missing head and existing lease/window/sensor cases
pass. Actual admission/deletion reproduction fails11.42s before the refinement;
corrected four-case target passes14.67s, including deletion SQLSTATE55P03 and
valid audited admission while a negative worker is held. Protected HTTP read
returns bounded503 during a writer and200 with the same session after release
(4.12s). Full lint/format219 and strict mypy126 pass.

Complete browser172 journeys pass18.3m. Initial functional run ends1119
passes/two outdated SQL-observer failures; those failures remain recorded.
Corrected audit/summary tests prove actual PostgreSQL blocking PIDs and retain
head/count/inventory assertions. Wrong key-only temporal mode cannot enter its
handler and leaves the lease intact. Fresh complete gate:1122 passed,2 capacity
deselected in1860.09s. The two required capacity cases also pass twice across
two immutable images, preserving exact facts/replay/finalization/audit. Rates:
23.335/21.884 and21.300/20.320 records/s, all conservative max bounds<=3.940s.

Native API and worker both reload current source using installed venv modules.
Saved pre-start51-table/514-row digests and private bundle remain exact;
key/writer and protected-reader exclusion checks, empty poll and13 doctor checks
pass. Proof and failed scratch-launch diagnostics are in state. No production
SLA, cold-start, native capture or independent assurance follows from this finite
local profile; those existing gates remain.

## NET-004 lock scope

[Checkpoint174](../174-connection-volume-capacity.md) extends conservative key-only completion to non-matching NET-004 version 1 event work. The scalar hint sees the original tenant-scoped revision and both counters. It uses exact integer arithmetic. Unknown rule versions and kinds keep the writer lock, as do possible positive matches and active evaluations whose approved limit cannot be established.

The current fenced task and canonical evaluator still validate the definition, original policy and result inside completion. A misclassified positive raises before recording an evaluation, match or audit event. The positive path and NET-003 finalization retain writer locking. The explicit reviewed allowlist does not expand automatically with the supported rule catalogue.

## Risks and scope

Future rules default to writer mode. New audit/aggregation work cannot enter the
key-only path without canonical rejection and regression review. A wrong hint
fails visibly rather than committing a positive or suppressing evidence. Privileged
SQL tampering and unanchored-chain limitations remain. No control/clinical action,
source schema, telemetry/payload class, provider/key, capture or deployment change.
All retained P0/P1/P2 and independent release gates remain required.

Primary semantics: [PostgreSQL18 row-lock matrix](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS)
and [SQLAlchemy2.1 locking flags](https://docs.sqlalchemy.org/en/21/core/selectable.html#sqlalchemy.sql.expression.GenerativeSelect.with_for_update).
Primary references justify the primitives; actual PostgreSQL/API/application
checks must establish this implementation's behavior before acceptance.
