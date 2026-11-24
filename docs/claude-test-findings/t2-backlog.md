# T2 fix-pass backlog (25 Nov 2026)

Sources: walkthrough.md, automated.md, baseline.md, f1c-gates.md, pinned-cdb4f10.md (added when complete), and the c004–c021 reports.

## A. Failures inherited from the base commit 79a88ce
Fix them on this branch with minimal, correct changes. Never weaken the intent.
- A1 `apps/api/tests/test_openapi_contract.py::test_checked_schema_matches_current_factory_and_all_operations_classified`: stale operation count (105 pinned; now ~167) and classification. Update the checked schema and classify every new operation correctly.
- A2 `test_openapi_contract.py::test_machine_expiry_is_documented_only_on_source_bound_operations`
- A3 `apps/api/tests/test_worker_cli.py::test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages`
- A4 `tests/integration/test_foundation.py`: the two MG015 legacy upgrade tests
- A5 `test_positive_expiry_storage.py::test_upgrade_and_empty_rollback_preserve_recorded_retention` (confirmed failing on base)
- A6 `test_event_snapshots` (6) and `test_baseline_constraints` (2), reported by F1 as failing on base. Re-verify, then fix.
- A7 `tests/test_local_tasks.py::test_web_task_passes_the_configured_port_without_selecting_another`: the env kwarg pin, possibly from our port changes in 88bec1f.

## B. Introduced by the program
- B1 `test_browser_wire_contracts`: add wire samples or coverage for every new browser operation (F1c, F5, F6, F7, F9 and others) so the coverage assertion passes.
- B2 `tests/app/passive-identity.spec.ts` fails on mobile after desktop because it picks the first device with the same name. Use unique names.
- B3 `tests/app/retention.spec.ts` depends on a `metadata-v1-normal` source that the isolated seed lacks. Make it self-seeding.
- B4 App suite flakiness under load: 429s from the 120-per-minute read budget, and sign-in "Session unavailable" in back-to-back runs. Fix in the e2e harness (per-journey identities and pacing) without raising production limits.
- B5 `ruff check` findings in `retention/identity.py` and `tests/integration/test_signal_evidence_retention.py`.
- B6 `uv.lock`: the cryptography entries were hand-inserted in F7. Regenerate with the pinned uv 0.13.7, keeping the version pins, and verify that `uv lock --check` passes.
- B7 The MinIO lab image (F9, `infra/compose/lab-worm.yaml`) pins a build released 23 Nov 2026. Re-pin by digest to a release at least 14 days old, and record its provenance.
- B8 WT-001 residual: switching away and back re-verifies the session and remounts the workspace, dropping open dialogs and drafts. Re-verify without remounting when the identity is unchanged.
- B9 WT-003: duplicate aborted requests on section load.
- B10 Walkthrough: capture-segment edit and archive is described in the guide but has no API. Decide whether the guide or the code is wrong; fix the guide, or file it as a gap. Don't build a new feature silently.
- B11 Settings bento has uneven gaps; use CSS columns or masonry-like grouping.
- B12 c011 backfill label: migrated handles can't carry `schema_0044_backfill`. Document it, or add a provenance field without breaking the schema.

## C. Verification
After the fixes, run the gates sequentially: lint, mypy, format, api:check, test:client, build, the full pytest suite in chunks, and the full app suite in batches. Record the results in `docs/claude-test-findings/t2-results.md`.
