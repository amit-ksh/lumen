# Browser final gates (Playwright app suite, fresh run)

Commit under test: `fe6f474` (branch `claude/program`, no source or test edits made in this run).
Worktree: `D:\personal\apps\mediguard\.claude\worktrees\program`.
Runs: sequential, one Playwright process at a time. Clean run log folder: scratchpad `run2` (per-batch `.log` and `summary.txt`).

## Commands

Each batch and lab is one call to the lab runner, which provisions an isolated schema on the test DB, starts the API on an OS-assigned port, and starts `next dev` on 127.0.0.1:3100 through Playwright's `webServer`:

```
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/<spec>.spec.ts ...
```

- B1 analyst, audit-anchors, audit, baselines
- B2 csv, dialogs, dns, identity
- B3 imports, inventory, investigation-holds, landing
- B4 mfa, overview, passive-identity, retention
- B5 saved-filter-retention, saved-filters, segments, sensor-certificates
- B6 sensors, session-visibility, settings, shell
- B7 tenant, users, volume-evidence
- B8 (extra, not in final-gates.md) audit-epoch-seal, device-erasure, identity-approval. These three specs are not in B1-B7; they only run cases under `--audit-epoch-scenarios` and `--identity-approval-scenarios`, which were not requested.
- Labs: `--volume-scenarios tests/app/volume-evidence.spec.ts`, `--positive-expiry-scenarios tests/app/retention.spec.ts`, `--configuration-retention-scenarios tests/app/inventory.spec.ts`, `--retention-scenarios tests/app/retention.spec.ts`
- Reruns: `tests/app/analyst.spec.ts:1262 --project=mobile`, `tests/app/baselines.spec.ts:258 --project=mobile`, `tests/app/mfa.spec.ts:58 --project=desktop`, `tests/app/analyst.spec.ts:1612` (new async assistance case, both projects), `tests/app/segments.spec.ts:75 --project=desktop`

## Per-batch results (clean run)

| Batch | Passed | Failed | Skipped | Exit | Wall time | Notes |
|---|---|---|---|---|---|---|
| B1 | 118 | 0 | 0 | 0 | 10.0 min | prior run: 110 / 2 / 0 |
| B2 | 59 | 0 | 1 | 0 | 3.8 min | skip: dialogs.spec.ts:90 desktop (phone-width check) |
| B3 | 40 | 0 | 2 | 0 | 2.7 min | skips: inventory.spec.ts:181 desktop and mobile (configuration-retention lab) |
| B4 | 31 | 0 | 17 | 0 | 2.4 min | prior run: 30 / 1 / 17. Skips: retention.spec.ts lab gates (positive-expiry, closed-run, retention-run cases) and mfa.spec.ts:58 mobile |
| B5 | 33 | 1 | 4 | 1 | 2.0 min | failure: segments.spec.ts:75 desktop (below). Skips: saved-filter-retention.spec.ts:85 and :184 (retention lab) |
| B6 | 68 | 0 | 4 | 0 | 4.3 min | skips: shell.spec.ts:124 desktop, shell.spec.ts:86 and :96 mobile (keyboard-only), settings.spec.ts:491 mobile |
| B7 | 30 | 0 | 22 | 0 | 1.7 min | skips: volume-evidence.spec.ts cases (volume lab) |
| B8 (extra) | 0 | 0 | 12 | 0 | 0.5 min | all 12 skipped: audit-epoch-seal, device-erasure, identity-approval (lab-gated, labs not run) |

Batch totals (B1-B8): 379 passed, 1 failed, 62 skipped.

## Scenario labs

| Lab | Passed | Failed | Skipped | Exit |
|---|---|---|---|---|
| volume | 22 | 0 | 0 | 0 |
| positive expiry | 9 | 0 | 19 | 0 |
| configuration retention | 18 | 0 | 0 | 0 |
| retention | 26 | 0 | 2 | 0 |

Positive-expiry and retention counts match the T4 run in `t2-results.md`.

## Failure

| # | Project | Test | Error (first lines) | Batch run | Alone rerun |
|---|---|---|---|---|---|
| 1 | desktop | `tests/app/segments.spec.ts:75` administrator edits, archives and restores a segment with revision history | `expect(received).toEqual(expected)`: axe `color-contrast` violations on `form > .eyebrow`, `form > .muted:nth-child(3)`, `form > .small.muted` (segments.spec.ts:69) | fail (B5) | fail (1 failed) - CONSISTENT |

The mobile variant of the same test passed in B5. Not yet diagnosed; the contrast on the form labels has not been investigated.

## Previous failures (rerun alone)

| Previous failure | Rerun | Result |
|---|---|---|
| `analyst.spec.ts:1262` mobile (formatted note persists across reload, overview heading timeout) | `analyst.spec.ts:1262 --project=mobile` | 6 passed (six-case loop, including analyst manual). Not reproduced. |
| `baselines.spec.ts:257` mobile (response body after navigation) | `baselines.spec.ts:257 --project=mobile` returned "No tests found". The test now starts at line 258, so the filter matched nothing. Rerun by line 258: 1 passed. | Not reproduced in the clean batch (B1 passed). |
| `mfa.spec.ts:58` desktop (axe timeout in 30 s) | `mfa.spec.ts:58 --project=desktop` | 1 passed. Not reproduced. |

New async assistance case, `analyst.spec.ts:1612` "an AI-assisted summary is offered with a notice and a button, never swapped in": 2 passed (desktop and mobile).

## Environment notes

- Excluded TCP ranges (`netsh interface ipv4 show excludedportrange protocol=tcp`): 50000-50059 (admin), 54849-55648 in 100-port blocks. The test DB port 56441 is outside the excluded ranges. The compose container `mgclaude-test-db-test-1` listens on 127.0.0.1:56441.
- The lab reads `TEST_DATABASE_URL` from the ignored `.env.test` (127.0.0.1:56441). No port or env override was set, and no committed config changed.
- The API listener uses an OS-assigned ephemeral port (bind to port 0). It did not collide with the excluded ranges.
- The web server uses 3100, which is outside the excluded ranges and free.
- The dev DB port 55440 is inside the excluded range, but the lab does not use it.
- The main checkout services (3000, 3001, 5432, 8000, 55432, 9200) were not touched.
- Playwright used the Chrome-based desktop and iPhone 13 projects.

## Process incident (own error, corrected)

A first run was started with `nohup ... &`. Its wrapper exited, so Claude Code did not track the process. A second run was then started while the first was still in B1. Both ran Playwright at the same time, which broke the one-process rule, and the second chain's B1 and B2 failed with "port 3100 already used" (exit 1, 33 and 35 s). Both chains and the stray `next dev` on 3100 were stopped with `taskkill /T /F`. No `app_e2e` or Playwright process remained, and port 3100 was free before the clean run. Those two failed batches are discarded and are not in the counts above. No Claude Code memory kill occurred during the clean run; free memory was about 6 GB at start.

## Not covered

- `audit-epoch-seal`, `device-erasure`, and `identity-approval` lab cases (`--audit-epoch-scenarios`, `--identity-approval-scenarios`) were not run. The 12 cases in B8 are all skipped.
- The three skipped and lab-gated cases in B2-B7 are as listed; none were run without their labs.
- Segments desktop failure: root cause not investigated (no source or test edits, per scope).

## Follow-up run (after fe6f474)

### segments.spec.ts:75 contrast failure: diagnosed and fixed

- Not reproducible alone at fe6f474 (3 consecutive desktop passes). Flaky, and the flagged nodes (`.eyebrow`, `.muted`, `.small.muted`) sit inside the `.editor-dialog` form.
- Root cause: `.editor-dialog` fades in with an `opacity` transition (`apps/web/src/app/pages.css`), so axe sampled the text mid-fade and measured a blended colour. The repo already documents this pattern for `page-in` (c009).
- Tokens are not the cause. Computed ratios: `--green` (#1d734b) is 5.82 on white, 5.44 on #f7f7f7, 4.97 on #e9eeee, 4.98 on #e5f0e7. `--secondary` (#53665d) is 6.13, 5.72, 5.23, 5.24 on the same backgrounds. All meet AA 4.5:1. The feature card overrides `.muted` with its own token. There is no dark theme for these tokens in the app.
- Fix: `.editor-dialog` transitions translate and scale only (no opacity). No axe rule or test change.
- Reruns with the fix: `segments.spec.ts` alone, desktop and mobile, 6 passed. `pnpm test:client` 398 passed, 0 failed. `pnpm build` ok. `scripts/mg.py lint` exit 0.
- Combined `baselines + dialogs + inventory + segments` run in one lab schema: 45 passed, 2 failed, 3 skipped. The failures are `segments.spec.ts:75` on both projects (`getByText('Loading')` count 18, not contrast). The same failure occurs with the CSS fix reverted (baselines + dialogs + segments: 28 passed, 3 failed, 1 skipped), so it is a pre-existing cross-spec data interaction when these specs share a schema, not caused by the fix. The batch layout B1-B8 does not combine them.

### B8 lab-gated suites (real results)

| Lab | Spec | Passed | Failed | Skipped |
|---|---|---|---|---|
| `--audit-epoch-scenarios`, desktop (fresh lab) | audit-epoch-seal | 2 | 0 | 0 |
| `--audit-epoch-scenarios`, mobile (fresh lab) | audit-epoch-seal | 1 | 0 | 1 (desktop-only race, by design) |
| `--identity-approval-scenarios` | identity-approval | 6 | 0 | 0 |
| `--identity-approval-scenarios` | device-erasure | 2 | 0 | 0 |

Lab notes: the audit seal test needs a fresh lab per project (a single lab with both projects fails mobile with `seal_execution_available: false` because desktop consumed the epoch). device-erasure and identity-approval share fixtures, so run in one lab with device-erasure first, 4 identity-approval cases failed on missing `IDENTITY-ARCHIVE-*` rows. Run identity-approval alone: 6 of 6 passed. Total across the 12 previously skipped cases: 11 passed, 1 skipped by design, 0 failed.
