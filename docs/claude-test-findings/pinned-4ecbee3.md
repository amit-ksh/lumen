# Pinned verification of 4ecbee3

- Checkout: `D:\personal\apps\mediguard\.claude\worktrees\program\.claude\worktrees\verify`
- Pinned SHA: `4ecbee3` (detached HEAD; `git checkout --detach 4ecbee3`, then `git rev-parse --short HEAD` = `4ecbee3`. The verify checkout was at 5e5a88e and clean before the checkout.)
- Setup: `uv sync --locked --all-packages` (absolute uv path) completed; `.env.test` present.
- Import check: the verify checkout's `.venv` imports `mediguard_api` from `apps/api/src` in the verify checkout.
- Backend method: chunked, one pytest process at a time, `--require-postgres -m "not capacity" -q -p no:cacheprovider`. Runner: scratchpad `p4-run.sh`, status `p4-status.txt`, logs `p4-chunk-<name>.log`.
- Integration split by filename into three chunks: 38 / 38 / 37 files (113 `test_*.py` files here; the 5e5a88e run recorded 38 / 38 / 36, so the count differs by one and was not investigated).
- `tests/conftest.py` is passed explicitly to the apiTests, packages, forwarder and top-level chunks so `--require-postgres` is registered.
- Browser method: program worktree `D:\personal\apps\mediguard\.claude\worktrees\program` at `4ecbee3`. Runner: scratchpad `p4-browser.sh`, status `p4-browser-status.txt`, logs `p4-browser-<name>.log`. Reruns: `p4-rerun.sh`, status `p4-rerun-status.txt`, logs `p4-rerun-<name>.log`.

## Status

- Step 1 (checkout + sync): done.
- Step 2 (backend chunks): done.
- Step 3 (browser): done, including reruns.

## Backend chunk results

| Chunk | Result | Duration |
|---|---|---|
| integ00 (tests/integration, third 1 of 3, 38 files) | 0 failed, 623 passed, 1 skipped, 2 deselected | 5069 s (1:24:29), pytest-reported 5033.43 s |
| integ01 (third 2 of 3, 38 files) | 0 failed, 485 passed, 1 skipped, 4 deselected | 2151 s (0:35:51), pytest-reported 2118.73 s |
| integ02 (third 3 of 3, 37 files) | 0 failed, 594 passed | 2647 s (0:44:07), pytest-reported 2595.63 s |
| apiTests (apps/api/tests, + tests/conftest.py) | 1 failed, 1018 passed, 1 skipped | 245 s (0:04:05), pytest-reported 241.64 s |
| packages (+ tests/conftest.py) | 0 failed, 137 passed | 4 s (pytest-reported 0.99 s) |
| forwarder (apps/forwarder, + tests/conftest.py) | 0 failed, 56 passed | 66 s (pytest-reported 64.32 s) |
| toplevel (tests/*.py) | 0 failed, 266 passed, 1 skipped | 13 s (pytest-reported 9.76 s) |

Skipped tests:
- integ00: `tests/integration/test_audit_anchors.py:345` needs a running lab MinIO (docker compose profile lab-worm).
- integ01: `tests/integration/test_offhost_backup.py:503` real MinIO not configured.
- apiTests and toplevel: 1 skip each, not identified further.

### apiTests failure (FLAKY)

- `apps/api/tests/test_ai_configuration.py::test_unrelated_provider_key_does_not_enable_or_enter_runtime[OPENAI_API_KEY-dotenv]`: `subprocess.TimeoutExpired` on a child `python -c` that imports `mediguard_api.factory` and builds a `TestClient`. Not an assertion.
- Rerun alone (the single test id, with `tests/conftest.py`): `4 passed in 24.42s`. All four parametrizations pass. FLAKY (passes alone). The child-process timeout cause was not diagnosed further.

## Browser results (program worktree, 4ecbee3)

### Port and setup

- `git rev-parse --short HEAD` = `4ecbee3`. `git status` was clean apart from this untracked findings file, which this run writes.
- `netstat -ano | findstr :3100` showed only TIME_WAIT entries and no LISTENING socket, so port 3100 was free. Nothing was killed.

### App suite batches (26 spec files in `tests/app/`, excluding `fixture.ts`)

| Batch | Result | Duration |
|---|---|---|
| b1 (analyst, audit-anchors, audit, baselines) | 111 ok, 1 failed (the wrapper aborts with `app_e2e_failed`; count from the `ok` lines, the summary is not printed) | 880 s |
| b2 (csv, dialogs, dns, identity) | 59 passed, 1 skipped, 0 failed (rc 0) | 325 s (summary 4.8 min) |
| b3 (imports, inventory, investigation-holds, landing) | 38 passed, 2 skipped, 0 failed (rc 0) | 206 s (summary 3.0 min) |
| b4 (mfa, overview, passive-identity, retention) | 31 passed, 17 skipped, 0 failed (rc 0) | 277 s (summary 4.0 min) |
| b5 (saved-filter-retention, saved-filters, sensor-certificates, sensors) | no test output; setup failed (rc 1) | 18 s |
| b6 (session-visibility, settings, shell, tenant) | 48 passed, 4 skipped, 0 failed (rc 0) | 212 s (summary 3.2 min) |
| b7 (users, volume-evidence) | 22 passed, 22 skipped, 0 failed (rc 0) | 110 s (summary 1.4 min) |

Skip reasons (verified in the specs):
- b4's 17 skips are in `retention.spec.ts`, gated by `test.skip(!lab)` (the `--retention-scenarios` lab) and `test.skip(!accounts.positive_expiry_scenarios)`.
- b7's 22 skips are in `volume-evidence.spec.ts`, gated by `test.skip(!accounts.volume_scenarios)` (the `--volume-scenarios` lab).

b5 setup failure: the log has only `app_e2e: owned resources cleaned` and `error: app_e2e_failed; inspect sanitized test output and test DB readiness`. The script sanitizes the underlying exception, so the cause is not visible. Candidates in `scripts/app_e2e.py`: `test_api_start_failed` (the API listener on an ephemeral port did not start within 30 s), a schema or migration failure, or the test database.

b1 failure (rerun FLAKY, see below): `tests/app/baselines.spec.ts:257:5` `[mobile]` "baseline approvals publish, retire and reactivate explicit empty policy with immutable history": `Test timeout of 30000ms exceeded`, then `apiRequestContext.post: Request context disposed`.

### Scenario labs

| Lab | Result | Duration |
|---|---|---|
| `--volume-scenarios tests/app/volume-evidence.spec.ts` | 17 passed, 5 failed (rc 1) | 138 s (summary 1.8 min) |
| `--positive-expiry-scenarios tests/app/retention.spec.ts` | 8 passed, 6 failed, 14 skipped (rc 1) | 122 s (summary 1.6 min) |
| `--configuration-retention-scenarios tests/app/inventory.spec.ts` | 16 passed, 0 failed (rc 0) | 115 s (summary 1.5 min) |

Lab failures:
- Volume (`volume-evidence.spec.ts:82:7` "reviews original volume with the approved counter boundary"): the axe check at `volume-evidence.spec.ts:75` (`toEqual([])`) reports `color-contrast`. Failed `[desktop]` admin, analyst and viewer, and `[mobile]` admin and analyst.
- Positive expiry (`retention.spec.ts`):
  - `:138:5` "administrator reviews retained positive evidence dependencies" (`[desktop]`, `[mobile]`): `toBeVisible` on the "Positive evidence dependencies" element in the "Synthetic source review" region: not found after 5 s.
  - `:255:5` "administrator recovers the exact positive evidence expiry receipt" (`[desktop]`, `[mobile]`): axe-style `toEqual([])` diff, about 515 lines, not a single rule ID, not fully triaged.
  - `:414:5` "administrator approves and disables the positive evidence period separately" (`[desktop]`, `[mobile]`): `expect(before.positive_evidence_days).toBeNull()` received `1` at `retention.spec.ts:427`.

### Reruns (each failing title once, alone, via `-g`)

| Test | Original run | Rerun | Classification |
|---|---|---|---|
| baselines.spec.ts:257 "baseline approvals publish, retire and reactivate explicit empty policy" | `[mobile]` failed (timeout) | `2 passed` (desktop, mobile), 48 s | FLAKY |
| b5 batch (4 files) | setup failure, rc 1 | `56 passed, 4 skipped`, rc 0, 239 s | FLAKY (setup failure did not recur; cause not diagnosed) |
| volume "admin reviews original volume…" | `[desktop]`, `[mobile]` failed | `2 failed`, both `color-contrast`, 49 s | CONSISTENT |
| volume "analyst reviews original volume…" | `[desktop]`, `[mobile]` failed | `2 failed`, both `color-contrast`, 45 s | CONSISTENT |
| volume "viewer reviews original volume…" | `[desktop]` failed, `[mobile]` passed | `2 failed`, `[desktop]` and `[mobile]`, both `color-contrast`, 45 s | desktop CONSISTENT; mobile failed on rerun after passing the first run, so it varied between runs. Counted as a failure. |
| positive "administrator reviews retained positive evidence dependencies" | `[desktop]`, `[mobile]` failed | `2 failed`, `toBeVisible` not found, 50 s | CONSISTENT |
| positive "administrator recovers the exact positive evidence expiry receipt" | `[desktop]`, `[mobile]` failed (axe diff) | `[desktop]` passed; `[mobile]` failed with `toBeVisible` not found (different error), 55 s | desktop FLAKY; mobile CONSISTENT as a failure, with a changed error |
| positive "administrator approves and disables the positive evidence period separately" | `[desktop]`, `[mobile]` failed (`toBeNull` received `1`) | `2 failed`, same `toBeNull` received `1` at line 427, 38 s | CONSISTENT |

### Browser totals

- App batches (first run): passed 350 (b1 111 + b2 59 + b3 38 + b4 31 + b6 48 + b7 22). Failed 1 (b1). Skipped 46 (b2 1 + b3 2 + b4 17 + b6 4 + b7 22). b5 did not run (setup failure), so its count is zero in the first run.
- Labs (first run): passed 41 (volume 17, positive 8, config 16). Failed 11 (volume 5, positive 6). Skipped 14 (positive).
- Reruns: b5 batch `56 passed, 4 skipped` (replaces the setup failure, so it adds 56 passed and 4 skipped).
- Failing tests after reruns: 11 (volume 6 across 3 titles, positive 5 across 3 titles), counting each project run. Of these, 9 fail with the same error as the first run, and 2 changed: volume viewer mobile (passed in the first run) and positive recovers mobile (different error on rerun).

Note: the first-run counts above are per-batch wrapper output. The app_e2e wrapper does not print an overall total, so the 350 figure is the sum of the batch `ok` or summary counts reported in this table.

## Totals across both parts

- Backend passed: 3179 (integration 1702 + apiTests 1018 + packages 137 + forwarder 56 + top-level 266). Backend failed: 1 in the chunked run (apiTests, flaky, passes alone).
- Browser passed: 350 app-batch tests plus 41 lab tests (first run). Browser failed: 12 in the first run (b1 1, volume 5, positive 6), of which 11 are consistent after reruns (the b1 baselines failure was flaky).

## Comparison with 5e5a88e

- Backend: 5e5a88e had 3155 passed and 8 failures, all integration. 4ecbee3 has 3179 passed and 1 flaky failure (apiTests). All 8 integration failures from 5e5a88e pass on 4ecbee3 (4 in integ00, 4 in integ02). The integration thirds are clean.
- New on this run: the apiTests flaky failure. Top-level passes 266 here versus 251 in 5e5a88e; integration has 113 files here versus 112. Neither difference was investigated.
- The integration run was chunked, not one process. The `t2-results.md` open item for a full single-process integration pass on the final SHA is still not met.
- The browser results are not compared against `pinned-5e5a88e.md` because that file does not record browser results.

## Caveats

- No source or test files were modified. No commits were made. Only this findings file was written.
- The verify checkout is at `4ecbee3` detached.
- The b5 setup failure cause is unknown; the rerun passed, so it is recorded as flaky without a diagnosis.
