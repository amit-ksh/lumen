# ADR-0024: Durable rule tasks and network match consequences

- Status: Accepted; scoped NET-001/002 implementation verified in checkpoint 45
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0013, ADR-0016, ADR-0021, ADR-0022

Separate durable dispatch from rule evaluation. An ingestion/source-completion
outbox row becomes `dispatched` only when its versioned rule tasks commit. Event
dispatch creates NET-001/002/003 v1 tasks; source completion creates the NET-003
finalization task. Unsupported handlers remain pending and are not acknowledged,
failed, or replaced by invented results. Dispatch status is not detection coverage.
This preserves historical work while implementations land incrementally.

NET-001/002 v1 evaluate only the event's original immutable mapping/baseline
selection. Require unambiguous high static identity and an active approved
baseline; missing/inactive policy or insufficient identity produces an explicit
not-applicable result, never blanket anomalies. NET-001 compares responder against
the exact peer snapshot. NET-002 compares port/transport against global or exact
peer-scoped services, ignoring application-service labels. ICMP/unknown transports
use the policy's null-port semantics, not a fabricated application service.

Every task/evaluation references a frozen rule specification digest. Results are
unique per event/rule/version. Matched evaluations produce immutable match evidence
and medium-severity/high-evidence-confidence alerts; identity confidence and
original clock quality remain separate. Unknown/skewed wall time in a registered
fixture is retained, not rewritten. These are investigative signals, not verdicts.

Group alerts exactly as ADR-0009: tenant, mapped device, responder tuple, rule
version and five-minute UTC source-time bucket. Related network alerts share a
device/responder/bucket incident. Preserve the union of evaluation matches and
source time extrema. New evidence never changes human incident status, assignment,
resolution reason/time or human version. No control/clinical action is available.

Use PostgreSQL SKIP LOCKED claims and expiring opaque lease tokens. Claim and
consequence commits are separate; completion validates the current token/deadline
under row lock. Consequences, audit and done status commit atomically. Lost claims
expire and recover; stale workers cannot acknowledge or back off another lease.
Failures retain safe fixed codes, bounded retry metadata and visible terminal
failure after the attempt budget, not raw exceptions. Tenant scopes are explicit
on all owned queries/writes. Internal scheduling enumerates bounded tenant IDs,
never accepts HTTP worker authority.

Worker transactions acquire tenant serialization before task/consequence locks,
matching existing configuration/audit mutations and avoiding lock inversion.
Read the exact referenced policy revision rather than re-resolving current config.
No rule/LLM can close/suppress incidents, change policy or infer device processes.

NET-003 rolling/late/finalization logic, SYS-001 durable timer episodes, raw/alert/
incident API/UI, scenarios and release gates remain required. This increment may
drain only implemented rules and reports remaining unsupported work explicitly.

## Queue polling refinement, 10 November2026

Checkpoint64 reuses one session-local claim implementation for public one-queue
claims and the rotated four-queue run_one scan. Empty checks share one short
transaction; the first claimed lease still commits before separate tenant-
serialized fenced consequence work. No row from an empty queue is retained.
Queue rotation, current clock, skip-locked claims, retry/expiry and every atomic
consequence/audit condition remain. Only the parameterless claimable SQL
expression structure is cached, never query results, tenant/clock values or
current authority. Full capacity and release acceptance remain required.

## Atomic claims and independent work,10 November2026

[Checkpoint65](../65-synthetic-pipeline-capacity.md) uses one atomic PostgreSQL
UPDATE from a materialized ordered SKIP LOCKED candidate, with fresh bound
scope/time/token values. Claim still commits before separate fenced consequence.
Dispatch loads the bounded frozen catalogue and existing task-key set once;
corrupt definitions roll back the entire preparation. Only SQL structure is
cached. [ADR-0036](ADR-0036-independent-worker-head-locks.md) defines independent
KEY SHARE work and canonical positive/temporal rejection; positive/temporal/
sensor consequences retain writer serialization and protected-read exclusion.
Actual complete functional/browser/native and finite Linux capacity gates pass;
retained native capture, saturation, release and P1/P2 commitments remain.
