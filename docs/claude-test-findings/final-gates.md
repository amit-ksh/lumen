# Final browser gates (QA run, fresh)

Worktree: `D:\personal\apps\mediguard\.claude\worktrees\program`
HEAD: `3ed1f57` (confirmed). Tree: clean apart from this findings file (`?? docs/claude-test-findings/final-gates.md`).
Port 3100 before run: no LISTENING socket (only TIME_WAIT entries from earlier runs).
Sequential runs only; one Playwright run at a time; `run_in_background` for each.
Scratch logs: `C:\Users\<user>\AppData\Local\Temp\claude\352b6112b954de82\222efc33-d047-4459-9ea5-26a983ed9ca3\scratchpad`

## Already verified at 3ed1f57 (recorded as given, not re-run)

| Gate | Command | Result |
|---|---|---|
| client unit tests | `pnpm test:client` | 381 pass |
| formatting | `pnpm format:check` | PASS |

## Step 1: browser app suite (27 specs in `tests/app/`, 7 batches)

| Batch | Specs | Passed | Failed | Skipped | Result |
|---|---|---|---|---|---|
| B1 | analyst, audit-anchors, audit, baselines | 110 | 2 | 0 | EXIT=1 (24.8m) |
| B2 | csv, dialogs, dns, identity | 59 | 0 | 1 | EXIT=0 (9.7m); skip name not printed by reporter |
| B3 | imports, inventory, investigation-holds, landing | 38 | 0 | 2 | EXIT=0 (6.3m); skip names not printed by reporter |
| B4 | mfa, overview, passive-identity, retention | 30 | 1 | 17 | EXIT=1 (7.7m). Skips are the intended scenario gates in retention.spec.ts (`test.skip` on positive-expiry flags) and a mobile-only skip in mfa.spec.ts |
| B5 | saved-filter-retention, saved-filters, segments, sensor-certificates | incomplete | 0 seen | incomplete | KILLED by Claude Code for critical low system memory while idle; no Playwright summary. Partial output: 1 ok (saved-filter-retention.spec.ts:263), 2 tests still in progress at kill (lines 85, 184). Not restarted (per system instruction; restart only when asked) |
| B6 | sensors, session-visibility, settings, shell | - | - | - | pending |
| B7 | tenant, users, volume-evidence | - | - | - | pending |

### B1 failures (trimmed, from `b1` run log)

1. `[mobile] tests/app/analyst.spec.ts:1262` formatted note analyst manual persists across reload for viewer review. `expect(getByRole('heading', { name: 'Overview' })).toBeVisible()` timed out after 5000ms, element not found (signIn helper, analyst.spec.ts:98).
2. `[mobile] tests/app/baselines.spec.ts:257` baseline approvals publish, retire and reactivate explicit empty policy with immutable history. `response.json: Protocol error (Network.getResponseBody): No data found for resource`; response body read after navigation.

### B4 failures (trimmed)

3. `[desktop] tests/app/mfa.spec.ts:58` a user enrolls an authenticator and signs in with a code, then a recovery code. `page.evaluate: Test timeout of 30000ms exceeded` (during axe-core accessibility scan).

Rerun status: pending (step 3, run alone after the suite and labs).

## Step 2: scenario labs (one per run)

| Lab | Command flag | Passed | Failed | Skipped | Result |
|---|---|---|---|---|---|
| volume | `--volume-scenarios tests/app/volume-evidence.spec.ts` | - | - | - | pending |
| positive expiry | `--positive-expiry-scenarios tests/app/retention.spec.ts` | - | - | - | pending |
| configuration retention | `--configuration-retention-scenarios tests/app/inventory.spec.ts` | - | - | - | pending |
| retention | `--retention-scenarios tests/app/retention.spec.ts` | - | - | - | pending |

## Step 3: reruns of failing tests (alone)

Pending. Each failure will be marked FLAKY or CONSISTENT.

## Totals

Pending (batch 1 only so far: 110 passed, 2 failed, 0 skipped).
