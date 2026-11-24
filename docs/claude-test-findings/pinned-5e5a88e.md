# Pinned verification of 5e5a88e

- Checkout: `D:\personal\apps\mediguard\.claude\worktrees\program\.claude\worktrees\verify`
- Pinned SHA: `5e5a88e` (detached HEAD, confirmed with `git rev-parse --short HEAD`)
- Setup: `uv sync --locked --all-packages` (absolute uv path) completed; `.env.test` present.
- Import check: the verify checkout's `.venv` imports `mediguard_api` from the verify checkout's `apps/api/src`, so the runs use the pinned code.
- Method: chunked, one pytest process at a time, `--require-postgres -m "not capacity" -q -p no:cacheprovider`. Runner: `pinned-5e5a88e` scratchpad `p5-run.sh`, logs `p5-chunk-<name>.log`.
- Integration split by filename into thirds: 38 / 38 / 36 files (`p5-integ00.txt`, `p5-integ01.txt`, `p5-integ02.txt`).
- `conftest.py` is passed explicitly to the apiTests, packages, forwarder and top-level chunks so the `--require-postgres` option is registered.

## Chunk results

| Chunk | Result | Duration |
|---|---|---|
| integ00 (tests/integration, third 1 of 3, 38 files) | 4 failed, 625 passed, 1 skipped, 2 deselected | 5172 s (1:26:12) |
| integ01 (third 2 of 3, 38 files) | 0 failed, 478 passed, 1 skipped, 4 deselected | 2078 s (0:34:37) |
| integ02 (third 3 of 3, 36 files) | 4 failed, 589 passed | 2376 s (0:39:36) |

### integ02 failures (trimmed)

- `tests/integration/test_sensor_gaps.py::test_migration_backfills_original_receipts_and_current_timer_without_changing_history`: `assert 503 == 200` on `heartbeat(...)`, status 503.
- `tests/integration/test_sensor_gaps.py::test_migration_rejects_inconsistent_first_receipt_before_changing_schema`: `assert 503 == 200` on `heartbeat(...)`, status 503.
- `tests/integration/test_source_completion.py::test_completion_job_same_source_binding_and_downgrade_protect_evidence`: `KeyError: 'source'`.
- `tests/integration/test_source_completion.py::test_prior_event_jobs_gain_explicit_kind_and_fixture_clock_without_rewriting_facts`: `KeyError: 'source'`.

Likely cause (not confirmed): the same setup pattern as integ00. A setup call (`heartbeat` or `register`) returns 503 "unavailable" or has no `source` key. Not diagnosed further.

| apiTests (apps/api/tests, + tests/conftest.py) | 0 failed, 1019 passed, 1 skipped | 100 s (0:01:39) |
| packages (+ tests/conftest.py) | 0 failed, 137 passed | 0.75 s (pytest-reported) |
| forwarder (apps/forwarder, + tests/conftest.py) | 0 failed, 56 passed | 54 s |
| toplevel (tests/*.py) | 0 failed, 251 passed, 1 skipped | 9 s |

### integ00 failures (trimmed)

- `tests/integration/test_detection_worker.py::test_prior_migration_preserves_pending_jobs_and_backfills_schedule`: `KeyError: 'source'` in `prepare()` (`register(env).json()["source"]`).
- `tests/integration/test_failure_windows.py::test_legacy_pending_temporal_task_is_backfilled_without_rewriting_original_facts`: `KeyError: 'source'` on `register(env).json()["source"]`.
- `tests/integration/test_failure_windows.py::test_legacy_dispatch_still_blocks_earlier_queue_history_downgrade`: `KeyError: 'source'` on `register(env).json()["source"]`.
- `tests/integration/test_failure_windows.py::test_unrecorded_legacy_arrival_order_outside_tolerance_blocks_upgrade_atomically`: `assert 503 == 200` in `prepare(env, "window-edges")`, body `{"error":{"code":"unavailable","message":"Service is unavailable"}}`.

Likely cause (not confirmed): three tests hit the same `register()` helper with no `source` in the response (the register call apparently failed); the fourth got a 503 from the same kind of setup call. Looks like a service-availability or fixture-setup issue, not a schema-drift one. Not diagnosed further.

## Totals (chunked run, 5e5a88e)

- Passed: 3155 (integ 625 + 478 + 589; apiTests 1019; packages 137; forwarder 56; top-level 251)
- Failed: 8 (all integration: 4 in third 1 of 3, 4 in third 3 of 3; third 2 of 3 clean)
- Skipped: 4 (integ00 1, integ01 1, apiTests 1, top-level 1)
- Deselected (`not capacity`): 6 (integ00 2, integ01 4)
- Errors: 0
- Duration: about 2 h 43 min of summed chunk time (integ00 1 h 26 min, integ02 39 min, integ01 35 min). Not a single-process wall clock.

## Comparison with cdb4f10 (21 failures) and T2

Fixed or no longer failing (from `pinned-cdb4f10.md`):
- All 14 schema-drift (`erasure_id` / upgrade-path) failures in integ00 and integ02 now pass (T2 items A4, A5, A6, P1, P3).
- `test_browser_wire_contracts.py::test_all_browser_operation_inputs_and_real_responses_match_javascript` now passes (B1).
- Two `test_process_recovery.py` port-allowlist failures now pass (P3).
- `test_local_tasks.py::test_web_task_passes_the_configured_port_without_selecting_another` now passes (A7).
- The three `apps/api/tests` base failures (`test_openapi_contract.py` x2, `test_worker_cli.py::test_follow_rotates...`) now pass (A1, A2, A3).

New or remaining (8 failures, none listed in cdb4f10 or t2-results):
- `tests/integration/test_detection_worker.py::test_prior_migration_preserves_pending_jobs_and_backfills_schedule`: `KeyError: 'source'`.
- `tests/integration/test_failure_windows.py::test_legacy_pending_temporal_task_is_backfilled_without_rewriting_original_facts`: `KeyError: 'source'`.
- `tests/integration/test_failure_windows.py::test_legacy_dispatch_still_blocks_earlier_queue_history_downgrade`: `KeyError: 'source'`.
- `tests/integration/test_failure_windows.py::test_unrecorded_legacy_arrival_order_outside_tolerance_blocks_upgrade_atomically`: 503 from `prepare`.
- `tests/integration/test_sensor_gaps.py::test_migration_backfills_original_receipts_and_current_timer_without_changing_history`: 503 from `heartbeat`.
- `tests/integration/test_sensor_gaps.py::test_migration_rejects_inconsistent_first_receipt_before_changing_schema`: 503 from `heartbeat`.
- `tests/integration/test_source_completion.py::test_completion_job_same_source_binding_and_downgrade_protect_evidence`: `KeyError: 'source'`.
- `tests/integration/test_source_completion.py::test_prior_event_jobs_gain_explicit_kind_and_fixture_clock_without_rewriting_facts`: `KeyError: 'source'`.

Grouping (likely, not diagnosed): all eight fail in setup helpers (`register()` returns no `source`, or `heartbeat`/`prepare` gets 503 "unavailable"). All are upgrade or migration tests in files that ran clean in cdb4f10. The 503s and the missing `source` key may share one cause. The pinned run did not rerun them in isolation, so whether they are test-order, lab-state or product regressions is open.

## Caveats

- No single-process full integration pass was done. The result of record is this chunked run.
- No source or test files were modified. No commits were made. Only this findings file was written.
- The `t2-results.md` open item for a full integration pass on the final SHA is still open. These 8 failures mean it is not met.
