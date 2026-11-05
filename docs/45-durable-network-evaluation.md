# Durable network evaluation checkpoint

## Scope and decisions

MG-091/092 now have durable dispatch and NET-001/002 execution. This increment
implements the network portions of MG-012/041/042/045/046/047 under
[ADR-0024](adr/ADR-0024-durable-rule-tasks-and-network-matches.md), extending
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md). Requirements
FR-006/008/009/010/011/014/018/019 and NFR-003/004/010/012 are affected. Full sprint,
scenario, future-resource authorization and release acceptance remain open.

The generic ingestion outbox is dispatched only after its frozen rule tasks
commit. Event dispatch creates NET-001/002/003 v1 tasks; finite completion creates
a NET-003 finalization task. `dispatched` describes durable routing, not completed
detection. Only implemented NET-001/002 v1 event tasks can be claimed. NET-003 tasks
remain pending with zero attempts; no placeholder evaluation acknowledges them.

Predicates read the exact original event mapping/baseline references, requiring
unambiguous high static identity and active approved policy. An active empty
baseline can match; missing/expired/retired/scheduled policy records an explicit
not-applicable result. NET-002 compares port/transport with global or exact-peer
policy scope; application labels do not infer services. ICMP/unknown transport
uses null policy ports. Original source/receive times and clock quality remain.

Matched results atomically create immutable evidence, medium-severity alerts with
separate high evidence/identity confidence, related network incidents, audit and
task completion. Alerts group by tenant/device/responder/rule-version/five-minute
UTC source bucket; incidents share device/responder/bucket across rules. Evidence
and membership are unique. Additional evidence preserves human status, version,
assignment and resolution fields. This is an investigative signal, never a
clinical/control action or compromise verdict. No new HTTP resource is exposed.

## Inspected files and implementation

Inspected AGENTS.md, implementation state/roadmap, requirements, detection and
correlation specification, backlog/sprint/traceability/risk documents, ADR-0009,
0013/0016/0021/0022/0023, repository implementation/detection/database skills,
existing source/ingestion/audit/baseline/configuration models and services,
migration environment and foundation/source/completion/forwarder tests, task
scripts, manifests/lockfiles, Git state and owned local services. The AXI skill
and its [TOON specification](https://toonformat.dev/reference/spec) inform the
small structured command output; no new formatter dependency is introduced.

Plan: extend queue/schema first, implement pure predicates and fenced transaction
handling, exercise actual PostgreSQL failures/races, add the bounded operator
command, verify prior/empty upgrades and normal fixture replay, then run gates
and record a checkpoint. Existing user work and earlier migrations are preserved.

Changed implementation:

- `0011_network_evaluation` adds seven constrained tables, frozen rule catalog,
  per-rule tasks/evaluations, network alerts/incidents and unique evidence/member
  links. Composite tenant/event/task/device/rule/parent FKs reject foreign and
  same-tenant wrong-parent evidence. A positive-only FK prevents attaching a
  not-matched evaluation as alert evidence.
- Existing generic jobs gain bounded attempt/retry/lease/finish fields, with
  schedule backfilled from original creation time. Migration preserves event,
  completion and seed history; downgrade rejects executed queue/evaluation data.
  Alembic metadata and readiness head are updated explicitly.
- `detection/rules.py`, `leases.py`, `models.py`, `worker.py` and `__main__.py`
  implement pure predicates, PostgreSQL SKIP LOCKED claims, opaque 30-second lease
  tokens, ten-attempt limits, safe retry codes and transactional consequences.
  Completion takes tenant serialization before task locks; stale/expired workers
  cannot acknowledge or reschedule a new lease. Failure rolls back consequences,
  then records bounded retry state. Terminal exhaustion stays visible.
- Ingestion/completion producers initialize the new schedule. Audit action/reason
  allowlists include evidence and incident membership. No raw exception, input
  record, authorization value or provider credential enters diagnostics.
- Rule, worker/PostgreSQL and CLI-negative tests cover predicates, historical
  policy, recovery, races, tenant/parent bindings, rollback and human disposition.
  Task aliases and current environment/status/traceability documentation change.

## Operator command

After an explicit migration and fixture ingestion:

```powershell
python scripts/mg.py worker
```

This is a finite operator drain, not a continuous worker service. It defaults to
1,000 actions and 100 tenants, makes a fair pass across the selected tenants per
round, and prints remaining unsupported/outstanding/failed work. Direct module
flags allow `--max-jobs 1..10000`, `--max-tenants 1..1000`, and keyset
`--after-tenant UUID`; when tenant selection is truncated, `next_after_tenant`
identifies the next-page cursor. Repeat from the beginning to retry due work.
Backoff and active leases can remain after a finite run; `work_outstanding` is
explicit. Failed jobs produce exit 1; invalid arguments exit 2 without echoing
values or reading configuration. No HTTP input grants worker authority.

The command checks the actual migration revision before work, runs only the
supported versions, and always reports `detection_coverage: partial`. A successful
exit is not acceptance of NET-003, SYS-001 or the full application.

## Actual verification

Focused rule/worker/command gate: **62 passed in 94.24s**, including **27 real
PostgreSQL tests** and 35 unit cases. Coverage includes positive/near-miss and
independent co-matches, explicit empty versus inactive policy, unknown/ambiguous
identity, original policy after later publication, completion dispatch, duplicate
HTTP replay, grouped repeat simulations, preserved human resolution/assignment,
concurrent claims/evaluators, lease expiry/stealing, rollback during expiry,
audit/commit failure, catalog corruption/backoff/terminal exhaustion, tenant and
same-tenant wrong-parent negatives, positive-only evidence FKs, migration backfill/
downgrade protection, CLI bounds/paging and argument redaction. A test initially
used the wrong assignment attribute; it now checks the actual persisted column.

Full Python regression: **665 passed in 1452.96s (24:12)**, including **383 real
PostgreSQL cases** and **282 non-PG cases**; none skipped. Actual command:
`.venv/Scripts/python.exe -m pytest -q --require-postgres --tb=short`.
Ruff check/format: **149 files**; strict mypy: **89 sources**, both pass. Frozen
OpenAPI remains unchanged (42 operations, 33 browser operations). Web lint/types/
format and production build pass; **48 client/session tests** pass. Actual
desktop/mobile API/PostgreSQL browser regression: **12 passed in 46.7s**, with
owned resources cleaned, including current keyboard/Axe/safe-string/session gates.
The host pnpm launcher emits the already-recorded Node engine notice; project
scripts/build use the pinned runtime.

JavaScript moderate-level and hash-required locked Python dependency audits
report no known vulnerabilities. An initial pip-audit invocation rejected an
unsupported option combination; the corrected locked-requirement audit passed.
No scanner filter or test gate was weakened. The separately failed Zeek image
scan remains an open release blocker.

Other actual commands: Ruff `check` and `format --check` over apps/packages/
scripts/tests; mypy over both apps' source, contracts/runtime source and scripts;
`pnpm api:check`, `test:client`, `lint`, `typecheck`, `format:check`, `build`;
`.venv/Scripts/python.exe -m scripts.app_e2e`; `uv build --package mediguard-api`;
locked all-package/group `uv export` followed by hash-required `pip_audit -r`;
`pnpm audit --audit-level moderate`; the worker, service doctor and native upgrade/
replay proofs described below. Source scanner reports **335 text files, zero
findings**; inventory has **341 entries**, **62 distinct local Markdown targets**
exist, and whitespace checks pass. Normalized staged bytes match verified files;
all ten earlier migrations, lockfiles and the credential-source rule are unchanged.

Native developer upgrade **0010 → 0011** passed model drift and exact before/after
comparison of the existing event, completion, pending jobs and seed phases; the
private bundle bytes remained unchanged. Only the verified owned API process tree
was stopped; it restarted hidden on loopback as launcher **25216**. All **13
doctor/service checks pass**. The real task command performed four actions:
two generic dispatches and two valid baseline near-miss evaluations. A repeat
performed zero actions. SQL verifies **one event, one completion, two dispatched
generic jobs, two completed NET-001/002 tasks, two pending NET-003 tasks with zero
attempts, two not-matched evaluations and zero alerts**, with a valid audit chain.
An actual duplicate HTTP replay adds no evaluation work and preserves credentials.
These are normal-fixture correctness checks, not distinct-event capacity evidence.

## Remaining work and limits

Next: MG-043/091/092 NET-003 rolling windows, late-anchor convergence and final
fixture watermark handling; MG-044 durable SYS-001 timer/gap episodes; MG-031
complete native/scenario corpus. MG-012/045/046 still need remaining rule/evidence
domains, and MG-053/054/094 need authorized raw/alert/incident APIs and complete
human workflow/UI. A continuously operated worker and measured retry/latency/
capacity/restart/restore acceptance remain required (MG-093/099/067).

Tenant serialization favors correctness over parallel throughput. Production
capacity, database least privilege/independent audit anchoring, hardware durability,
clock operations, long-term retention, remote CI/fresh-machine and release evidence
are unproven. The full feature ledger and all later P1/P2 commitments are retained.
The rejected payload probe remains unexecuted and needs explicit new authorization;
MG-107 image hardening remains blocked by its recorded vulnerability findings.

No OpenAI/cable credential was accessed or used. External AI remains disabled and
requires credentials explicitly supplied for this repository and its existing
provider/egress gates. No real traffic, payload inspection, capture, device agent,
control, push or deployment was performed. The full implementation goal remains
**active**.
