# Checkpoint 163 - Connection volume policy storage

[MG-098](22-issue-backlog.md) · [FR-014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## Verified storage contract

Schema `0031_baseline_connection_limit` adds an optional `connection_byte_limit` to immutable baseline revisions. The database accepts null or an exact integer from 1 through `2**63 - 1` on an active revision. It rejects zero, negative values and a limit on a retired revision. Existing baselines upgrade with null. Downgrade takes the table lock and refuses to erase a non-null recorded limit.

The historical migration test compares the full original policy data before the additive column, downgrades to schema 0030, upgrades to 0031 and verifies that the null-column projection matches. Alembic checks the model against the migrated database.

This checkpoint supplies the storage prerequisite. The API and dashboard publication contract, task selection, NET-004 predicate, evidence and forwarder acceptance continue under the [implementation plan](mg098-connection-volume-plan.md). The field is internal at this increment. The current published baseline API has no volume control and the worker schedules its existing rules.

## Historical seed regression

The combined baseline run initially reported 49 passes and one failure. Its schema 0006 migration fixture called today's credential producer, which attempted to insert the later `proof_erasure_run_id` column. The source migration test had the same historical call site.

Both tests now use one test fixture that verifies the original prepared sensor identity and inserts the original credential fields. It confines itself to schemas 0006 and 0007 and omits the later sensor scheduler. The production seed continues to use its current credential and scheduling path. The focused rerun passed all ten selected storage and historical-upgrade cases in 31.54 seconds. The final combined baseline constraints, API, history and source constraints run passed all 64 cases in 177.90 seconds. [Historical producer fixture](../tests/conftest.py) · [Baseline constraints](../tests/integration/test_baseline_constraints.py) · [Source constraints](../tests/integration/test_source_constraints.py)

Ruff passed and reported 590 files formatted. Strict mypy passed on 177 sources. The API wheel and source archive built offline with the pinned backend. OpenAPI and all 96 browser operations matched the checked contracts.

The final staged whitespace check passed, 23 changed local Markdown links resolved, and the local secret scan found zero findings across all 15 checkpoint paths. Broader detector, UI, native producer, capacity and release acceptance remain part of the implementation plan.

## Branches and next work

This work is isolated on `codex/mg098-volume`, derived from `33b50b4`. The retention branch stays at that verified schema 0030 revision. The user approved its protected local promotion on 21 November 2026 after automatic review had required explicit approval. Complete that promotion independently of the schema 0031 volume work.

MG-098 next needs the reviewed baseline API and dashboard field, original-policy task selection and the predicate/evidence acceptance described in ADR-0046. Identity-change rules under MG-081/098 retain their passive-source approval. MG-066 later record lifecycles, MG-067/103 managed recovery and all broader release gates remain open.
