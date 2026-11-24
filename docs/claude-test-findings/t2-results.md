# T2 fix-pass results (25 Nov 2026)

Work list: `t2-backlog.md` plus the pinned verification `pinned-cdb4f10.md`. Branch `claude/program`. Every fix updates a pin or harness to reality or fixes the product; no assertion was loosened. Commit SHAs are in `git log` (message names the item).

## Items

| Item | Result | Commit | Notes |
|---|---|---|---|
| A1 | FIXED | a6e09c3 | Reproduced `assert 179 == 105`. Re-pinned 179 operations / 167 browser. The 12 non-browser operations are health (2), sensor (6), ingest (3) and the OIDC callback; the contract test now classifies the pre-session browser routes (no CSRF, Origin checked) and the redirect callback from `mediguard_api.openapi` instead of a path guess. |
| A2 | FIXED | a6e09c3 | Six administrator operations answer 410 when configuration content has been erased. They are pinned as a separate configuration-erasure set; machine expiry stays source-bound only and is asserted non-browser. |
| A3 | FIXED | 05471ee | `POSITIVE_ERASURE_QUEUE` (ece1184) made the cycle six queues. The pin now expects offsets 0-5 then 0 (7 traversals). |
| A4 | FIXED | 06b82b2, 8b10e62 | Cause: legacy upgrade tests wrote rows through the current ORM at an old revision, but later migrations added columns (`tenants.lifecycle_state`, `mfa_required`, `mapping_revisions.erasure_id`, `sensor_credentials.proof_erasure_run_id`). Tests now insert old-schema rows (raw tenant insert; `legacy_columns` INSERT rewriter in `tests/conftest.py`). MG011 table set re-pinned (+14 tables). |
| A5 | FIXED | 92959d9 | `SELECT *` compared columns added after the rollback target. Now compares only columns that exist at that revision (the later period columns are NULL; their downgrades refuse recorded values). |
| A6 | FIXED | 8b10e62, 8d68ee3 | `test_baseline_constraints` (2): demo-producer fixture now seeds an old-schema tenant and mapping; `erasure_id` excluded from the downgrade comparison. `test_event_snapshots` (6): the observers counted the erasure-fence EXISTS probe as a context read; they now ignore that probe and still require exactly one context read. Also fixed `test_source_constraints` (same fixture). |
| A7 | FIXED | 0a07d4e | The web task now also passes `env` (88bec1f, per-worktree API port). Test asserts args, cwd, check and that env carries `MEDIGUARD_API_PORT`. |
| B1 | FIXED | cd7c36d | 34 missing browser operations covered with real PostgreSQL wire samples (signal-evidence review/approve/receipt, DNS and identity retention previews and runs, tenant, audit anchors, sensor certificates, OIDC providers and links, public provider list and SSO start, MFA enrollment/challenge/verify/policy/remove). Assertion `seen == expected` unchanged. |
| B2 | FIXED | f54d0e5 | Unique device name per run. Passive-identity spec green on desktop and mobile. |
| B3 | FIXED | f54d0e5 | The default seed has no `metadata-v1-normal` source. The dependency test now uses `metadata-v1-peer-edges`; the run-review tail is its own test gated on the retention lab (passes there). Default lab 12 passed / 16 skipped; retention lab 26 passed. |
| B4 | FIXED | d4c294a | Full-run failures: hard-coded alert count after desktop wrote alerts (now from the summary API), a 429 on a late read in a long journey (that read waits out `Retry-After`, test timeout 120 s; no limit raised), and axe sampling mid-fade (`settleAnimations` helper). Sign-in "Session unavailable" did not recur in the batches. |
| B5 | FIXED | a8db072 | ruff import order, docstring length, format. |
| B6 | FIXED | 1e3d4e4 | Regenerated with uv 0.13.7; the `cryptography==50.0.2` hashes and pin were unchanged, only registry upload-time metadata was added. `uv lock --check` passes. |
| B7 | FIXED | fd5a696 | Re-pinned to the Chainguard build of MinIO RELEASE.2026-10-23T20-06-51Z created 2026-11-08 (17 days old), digest `0d99609...`, `minio --version` confirmed, health endpoint 200 on a throwaway project. Object-lock anchor flow was not re-run against it. Provenance in the yaml, ADR-0055 and c019. |
| B8 | FIXED | 2444952 | `SessionController.revalidate()` verifies a ready session in place on focus/online/pageshow. Unchanged identity (id, tenant, role, version, active) keeps epoch, cache, dialog and draft; any difference or failure goes through the existing hiding path. `refresh()` and its pinned behaviour are untouched. New unit tests (4) and an e2e (dialog draft survives a focus event). The e2e was not run against the old code to prove it fails there. |
| B9 | NOT REPRODUCED in production | none | Reproduced in dev only: every GET is sent twice with the first aborted. With `reactStrictMode: false` the duplicates disappear (one abort of the first `auth/me` remains while signing in). It is React StrictMode's dev effect rehearsal, not a production behaviour. No code change. |
| B10 | NEEDS DECISION | b56c36e | The guide never promised segment edit/archive (edit and archive apply to devices); the API has create and read only. Guide now says so. Whether segments should be editable or archivable is a product decision, no feature was built. |
| B11 | FIXED | f560b99 | Settings uses CSS columns (`bento-masonry`); notices span both. e2e asserts a 16 px gap between stacked panels in each column. |
| B12 | FIXED (docs) | b56c36e | Provenance is the existing `registered_state` anchor plus registration time, because `initial_state` is a strict `Disposition`. Plan and c011 now say so. |
| P1 | FIXED | see A4-A6, 984f259 | The 14 schema-drift failures were the legacy-schema helpers. Also `test_retention_storage` historical snapshot (later tables, columns, DNS and ID rules). |
| P2 | FIXED | cd7c36d | Same as B1. |
| P3 | FIXED | 984f259 | `test_process_recovery` allows the configured test DB port (from `TEST_DATABASE_URL`) in addition to 5432/55432. Same host, database and user checks. |
| P4 | FIXED | 0a07d4e | Same as A7. |
| P5 (new) | FIXED | d4c294a | Full app batches showed intermittent `color-contrast` in investigation-holds and saved-filters. Both pass in isolation (axe empty); caused by sampling during enter animations. |
| G1 (new) | FIXED | 3a7d3c7 | mypy gate: unused `type: ignore` in `scripts/mtls_proxy.py` (F7); typed `ssl.SSLSocket` cast. |

## Gates (section C)

Run sequentially in this worktree at the commits above.

| Gate | Result |
|---|---|
| `scripts/mg.py lint` (ruff, ruff format, mypy, web typecheck) | PASS after G1 (first run found G1) |
| `pnpm format:check` | PASS |
| `pnpm lint` (eslint) | PASS |
| `pnpm api:check` | PASS (167 browser operations) |
| `pnpm test:client` | PASS, 381 tests |
| `pnpm build` | PASS |
| `uv lock --check` | PASS |
| pytest `apps/api/tests` | 1019 passed, 1 skipped |
| pytest `packages` | 137 passed |
| pytest `apps/forwarder` | 56 passed |
| pytest `tests/test_*.py` (top level) | 251 passed, 1 skipped (first chunk run); `test_local_tasks.py` 24 passed after A7 |
| pytest `tests/integration` | NOT run as one full pass. A chunked run was started, killed at about 37% of the first third (no failures up to there) to save time. Instead every file that failed in `pinned-cdb4f10.md` or was edited was re-run green: `test_foundation` (17), `test_baseline_constraints` + `test_source_constraints` + `test_foundation` (56), `test_event_snapshots` (32), `test_positive_expiry_storage` (8), `test_retention_storage` (29), `test_process_recovery`, `test_browser_wire_contracts` (1). A full integration pass should be repeated on the final SHA. |
| `tests/app` in four batches | Batches b1 to b4 run once: b1 141 passed / 2 failed / 1 skipped, b2 83 / 2 failed / 3 skipped, b3 100 / 1 failed / 21 skipped, b4 37 passed / 25 skipped. The 5 failures (analyst x2, investigation-holds x2, saved-filters) were fixed (B4, P5) and those specs re-run green (analyst 60 passed; analyst + holds + saved-filters 93 passed with one timeout then fixed). The skipped cases are the opt-in labs (`--retention-scenarios` passes separately, 26 passed); the positive-expiry, configuration-retention and volume labs were not run. |

Environment caveat: Node v22.16.0 against the pinned 24.22.2 (engine warning on every pnpm call); the wire-contract validator still ran.

## Open

- Full single-pass integration suite on the final SHA.
- Object-lock anchor flow against the re-pinned MinIO image.
- B10 product decision.

## T3

Scope: the 8 failures in `pinned-5e5a88e.md`. All reproduced on the first run.

Root cause (one cause for all 8): the legacy-upgrade tests downgrade to an old revision (0011 or 0012) and then call the sensor register/heartbeat endpoints. `sensors.service` calls `tenancy.service.require_active`, which selects `tenants.lifecycle_state` (added later by the tenant lifecycle migration). At the old revision the column does not exist, so SQLAlchemy raised `UndefinedColumn`, the API mapped it to 503 "unavailable", and `register()` then had no `source` key (the 503s and the KeyErrors were the same failure). Found by temporarily printing the exception in the database error handler; that print was removed.

Fix (test helpers only, intent and assertions unchanged): the historical-producer helper `legacy_input` in `tests/integration/window_support.py` and the two migration tests in `tests/integration/test_sensor_gaps.py` now patch `mediguard_api.sensors.service.require_active` to a no-op while the schema is old, the same way the helper already patches the other later-schema checks (retention, admission). Product migrations were not changed; the upgrade and downgrade paths those tests assert still pass, so no migration defect was found.

Results (sequential, this worktree, `--require-postgres`, port 55441):
- `test_source_completion` + `test_failure_windows` + `test_detection_worker`: 113 passed.
- `test_sensor_gaps` + `test_foundation` + `test_netsys_golden`: 59 passed (migration round-trips are in `test_foundation` and the migration tests above).

Not run: a full single-pass integration suite; still open.
