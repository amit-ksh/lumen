# Failures already on the base commit

These tests were run on the untouched base `79a88ce` (`codex/mg098-volume`), in a detached worktree, on 24 Nov 2026:
`pytest apps/api/tests/test_openapi_contract.py apps/api/tests/test_worker_cli.py` gave 3 failed, 16 passed.

- `test_openapi_contract.py::test_checked_schema_matches_current_factory_and_all_operations_classified`
- `test_openapi_contract.py::test_machine_expiry_is_documented_only_on_source_bound_operations`
- `test_worker_cli.py::test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages`

They came in with the base, not with Claude program changes. T2 should fix them, or report them to Codex if the fix belongs on their branch.
