# Pinned verification of cdb4f10

- Checkout: `D:\personal\apps\mediguard\.claude\worktrees\program\.claude\worktrees\verify`
- Pinned SHA: `cdb4f10` (detached HEAD, confirmed with `git rev-parse --short HEAD`)
- Setup: `uv sync --locked --all-packages` completed (86 packages resolved, 83 checked). Absolute uv path used because the relative path in the brief pointed to the wrong location.
- `.env.test` present in the verify checkout (test DB on port 55441).

## Step 1: full backend suite (killed)

Command: `uv run --locked --all-packages pytest --require-postgres -m "not capacity" -q -p no:cacheprovider`

Status: KILLED by the system at about 68% (memory-pressure reap while the session was idle). No summary line, so no final counts or durations. Not treated as a result.

## Step 2: chunked rerun (per coordinator instruction)

Runner scripts and logs are in the session scratchpad (`chunks.sh`, `chunks2.sh`, `chunk-<name>.log`, `chunks-summary.txt`). One pytest process at a time, `-m "not capacity"`, `--require-postgres`.

| Chunk | Result | Duration |
|---|---|---|
| integ00 (tests/integration, file third 1 of 3, 36 files) | 12 failed, 591 passed, 2 deselected | 6634 s (1:50:34) |
| integ01 (third 2, 34 files) | 370 passed, 4 deselected, 0 failed | 1670 s (0:27:49) |
| integ02 (third 3, 35 files) | 5 failed, 548 passed | 2242 s (0:37:21) |
| toplevel (tests/*.py) | 1 failed, 220 passed | 10 s |
| apiTests, packages, forwarder | see below | |

First attempt at apiTests, packages and forwarder failed at argument parsing (exit 4): `--require-postgres` is defined in `tests/conftest.py`, which is not loaded when pytest is given only paths outside `tests/`. Those three were rerun with `tests/conftest.py` passed as an extra argument. That is a runner change only; no test or source file was edited.

### Failing tests and groups (integ00, integ02, toplevel)

**Group A: schema/migration drift on upgrade paths (likely cause: DB schema missing `erasure_id` on `mapping_revisions` and related columns, i.e. the test DB or migration head is out of step with the models)**
- integ00: `test_foundation.py::test_MG011_empty_migration_and_model_drift`, `test_foundation.py::test_MG015_sensor_upgrade_preserves_existing_mapping_snapshot_and_audit`, `test_foundation.py::test_MG015_demo_marker_upgrade_preserves_sensor_credential_and_receipt`, `test_baseline_constraints.py::test_baseline_upgrade_preserves_prior_seed_and_audit`, `test_baseline_constraints.py::test_empty_connection_limit_upgrade_preserves_existing_policy`
- integ00 (`test_event_snapshots.py`): `test_original_event_time_selects_configuration_and_preserves_inactive_reason[active|missing|not_yet_effective|expired|retired]` (5 cases), `test_ambiguous_candidates_are_durable_without_guessed_identity`. Error: `column "erasure_id" of relation "mapping_revisions" does not exist`, plus `assert 2 == 1` (`len([1, 1])`).
- integ02: `test_positive_expiry_storage.py::test_upgrade_and_empty_rollback_preserve_recorded_retention`, `test_retention_storage.py::test_empty_rollback_and_prior_upgrade_preserve_old_rows_without_enabling_retention`, `test_source_constraints.py::test_prior_schema_seed_and_audit_survive_upgrade_with_no_drift`

**Group B: browser wire contract (not diagnosed)**
- integ00: `test_browser_wire_contracts.py::test_all_browser_operation_inputs_and_real_responses_match_javascript`

**Group C: test-harness port allowlist (environment-specific, not a product defect)**
- integ02: `test_process_recovery.py::test_installed_api_worker_crashes_preserve_admission_lease_and_human_state[new-peer-1-NET-001-1]` and `[failures-6-NET-003-2]`. Assertion at line 73/83 accepts only ports 5432 or 55432 (or a database-outage port), so the test DB on 55441 fails it.

**Group D: pnpm invocation expectation (not diagnosed)**
- toplevel: `test_local_tasks.py::test_web_task_passes_the_configured_port_without_selecting_another`. Expected `pnpm dev --port 4310` call shape differs from the recorded call.

## Known failures from baseline.md

`baseline.md` lists three failures on base `79a88ce` in `apps/api/tests` (`test_openapi_contract.py` x2, `test_worker_cli.py::test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages`). Those are in the apiTests chunk, which is still being collected (see below). None of the Group A to D failures appear in `baseline.md`.

### Rerun results for apiTests, packages and forwarder (with conftest loaded)

| Chunk | Result | Duration |
|---|---|---|
| apiTests (apps/api/tests) | 3 failed, 953 passed, 1 skipped | 100 s |
| packages | 137 passed | 3 s |
| forwarder (apps/forwarder) | 54 passed | 59 s |

apiTests failures are the same three base failures recorded in `baseline.md`, all reproduced on cdb4f10:
- `apps/api/tests/test_openapi_contract.py::test_checked_schema_matches_current_factory_and_all_operations_classified`
- `apps/api/tests/test_openapi_contract.py::test_machine_expiry_is_documented_only_on_source_bound_operations`
- `apps/api/tests/test_worker_cli.py::test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages`

## Totals (chunked run, cdb4f10)

- Passed: 2873
- Failed: 21 (12 integration in integ00, 5 in integ02, 1 top-level, 3 apiTests)
- Skipped: 1 (apiTests)
- Deselected (`not capacity`): 6
- Errors: 0
- Duration: about 2 h 59 min of summed chunk time (integ00 alone 1 h 50 min). Not a single-process wall clock.

Of the 21 failures, 3 are already known on base (`baseline.md`). The other 18 are not in the baseline: 14 in Group A (schema drift on upgrade paths; 11 in integ00, 3 in integ02), 1 in Group B, 2 in Group C (test-harness port allowlist), and 1 in Group D (pnpm call shape, toplevel). Only the error excerpts shown above were checked; the Group A cause is inferred from the `erasure_id` error and not confirmed for every test.

## Caveats

- The full single-process suite was not completed; the chunked totals are the result of record for this run.
- Group A has 13 tests failing with `column "erasure_id" of relation "mapping_revisions" does not exist`. Verify whether the test DB on 55441 is migrated to the pinned head before treating this as a code defect.
- No source or test files were modified. Only this findings file was written.
