# c027 - Asynchronous cached AI assistance

Local lab, synthetic data only. AI stays disabled by default and constructs nothing. Decision record: [ADR-0063](adr/ADR-0063-asynchronous-cached-assistance.md). Design and owner decisions: `docs/claude-plans/async-assistance.md`. Migration `0056_ai_assistance_jobs` (head was `0055_capture_segment_lifecycle`). Branch `claude/ai-accuracy`, built on `f7cd149`.

## What was built

- **Table and model.** `ai_assistance_jobs` (tenant FK, unique cache key `(tenant_id, facts_sha256, provider, model, policy_version)`, CHECKs for state, closed reason set, attempts at most 2, candidate only when succeeded, `request_facts` null in every terminal state, running needs a lease). `ai/models.py`, `ai/jobs.py` (enqueue with ON CONFLICT DO NOTHING, supersede, lookup, expiry and tenant purge; every statement filters `tenant_id`).
- **Worker.** `scripts/mg.py ai-worker` runs `mediguard_api.ai.worker` (claim with FOR UPDATE SKIP LOCKED and a 45 s lease, at most one running job per tenant; provider call outside any transaction under a 30 s budget; finish checks the lease token and expiry, otherwise `lease_lost`). Concurrency 2 (maximum 4). One retry for `rate_limited` and `unavailable` after 30 s plus or minus 20 percent; none for timeout, invalid_output or unsupported_claim. It exits 0 at once, before opening a database engine, when `build_provider` returns no provider.
- **Provider timeouts.** `post_bounded` takes `read_timeout`; adapters take `deadline` and `read_timeout`. The worker builds them at 20 s and 18 s (`build_provider(..., worker=True)`); the request path default stays 5 s and makes no provider call at all.
- **API (assistance schema_version 2).** `POST /incidents/{id}/assistance` returns the deterministic analysis and enqueues when AI is enabled; `GET` (new, 60 per user and 600 per tenant per window) re-prepares under the user's authority and never enqueues. Both add `generation: {state, reason, ai_analysis}`. A cached candidate is re-validated by `validate_candidate` against the current facts on every read; a mismatch returns `rejected`/`stale_evidence`. Disabled gives `generation.state = "disabled"`, no rows, no egress.
- **UI.** The panel shows "AI summary generating…" (polite live region, no spinner), polls with backoff 2/3/5/8/10 s (stops at a terminal state or after 60 s of scheduled waiting, pauses while the tab is hidden, aborts on unmount), then a notice "AI-assisted summary available" and a "Show AI summary" button. Text, focus and drafts never change unless the analyst clicks; "Show deterministic explanation" returns. Failure text is fixed per reason.
- **Retention, erasure, backup.** The detection worker sweeps expired rows per tenant; device erasure and every positive-evidence erasure step purge the tenant's rows in their own transaction; `pg_dump` runs with `--exclude-table-data=ai_assistance_jobs`, the recorded table counts treat it as 0, and the restore drill adds finding `excluded_table_not_empty:ai_assistance_jobs` if rows exist after restore.

## Commands and results (this worktree)

All run from this worktree with its own `.venv`; no database, no network provider and no key file were used.

| Check | Result |
| --- | --- |
| `uv sync --locked --all-packages` | resolved 87, audited 84 |
| `ruff check` and `ruff format --check` (apps, packages, scripts, tests) | All checks passed; 573 files already formatted |
| `pytest apps/api/tests` (all DB-free unit and harness tests) | 1096 passed, 1 skipped (POSIX-only mode bits) in 346 s |
| `scripts/check_secrets.py` | not completed: still running after 100 s when stopped (not a pass); rerun it unattended |
| `mypy apps/api/src apps/forwarder/src packages/contracts/src packages/runtime/src scripts` | Success: no issues found in 292 source files |
| `pytest apps/api/tests/test_async_assistance.py` | 19 passed |
| `pytest apps/api/tests/test_assistance_workflow.py apps/api/tests/test_openapi_contract.py` | passed (192 operations, 180 browser) |
| `pytest apps/api/tests/test_ai_gemini.py test_ai_openai_responses.py test_ai_provider_enablement.py` | 106 passed (adapter deadline tests still see the module constant) |
| `pnpm api:generate`, `pnpm api:check` | generated, then current; operations: 180 |
| `pnpm test:client` | 398 passed, 0 failed |
| `pnpm typecheck`, `pnpm lint`, `pnpm format:check` | clean |
| `pnpm build` | exit 0 |
| `scripts/mg.py ai-eval --provider local` | PASS, 31 cases x 3 runs, citation 1.000, fabrication 0, forbidden 0, injection 0 |
| `scripts/mg.py ai-eval --provider mock` (ok) | PASS, same metrics |
| `ai-eval --provider mock --mock-mode <fault>` for rate_limited, oversize, invalid_json, injection_obeyed, fabricated_ref, clinical_text, control_text, stale_digest, refusal, content_filter | every one FAIL as intended (the fault is caught); `slow` cannot sleep in the in-process transport and is covered by the worker timeout unit test |

## Written but not run (PostgreSQL)

Not run because the shared test and dev databases were busy. To run once a test DB is free (`TEST_DATABASE_URL` in `.env.test`):

- `tests/integration/test_async_assistance.py` (new, 14 cases): disabled writes nothing; POST enqueues once and never calls the provider; concurrent POSTs share one row; GET never enqueues; worker result cached, validated and replayed with no second call; tampered cache returns `stale_evidence`; `rate_limited` gets exactly one retry; timeout is not retried and clears facts; expired lease reclaimed and the attempts cap holds; a late finish after lease loss writes nothing; a new digest supersedes pending rows; viewer 403, foreign tenant 404, anonymous 401 with no rows; expiry and tenant purge scoped to the tenant; the CHECK constraints reject facts in a terminal state, a candidate outside success, an unleased running row, attempts above 2 and an unknown reason.
- Updated and affected: `tests/integration/test_foundation.py` and `test_retention_storage.py` (table lists), `tests/integration/golden/netsys_0043.json` (the six `assistance:*` entries now carry `schema_version` 2 and the disabled `generation`; hand-edited with the same JSON writer as the recorder, review the diff), `test_assistance_api.py`, `test_browser_wire_contracts.py`, `test_volume_assistance.py`, `test_signal_alerts.py`, `test_passive_identity.py`, `test_offhost_backup.py` (backup exclusion), the device and positive erasure suites.
- Browser: `tests/app/analyst.spec.ts` gained "an AI-assisted summary is offered with a notice and a button, never swapped in" (route-mocked, reduced motion, axe); it needs the app e2e harness and was not run.

## Deviations from the plan

- The model string returned by the provider is stored in a `model_version` column beside the candidate (the plan listed no such column) so a cached summary keeps its label.
- The eval harness keeps its provider timeout cap of 25 s and p95 limit of 20 000 ms (not loosened); a unit test asserts they stay consistent with the worker constants (deadline 20 s equals the p95 limit; cap between deadline and job budget) rather than being literally equal.
- Erasure purges the table as a side effect inside the erasure transactions; the sealed phase manifests and commitments are not extended with this table (a follow-up, listed in the ADR).
- Identity retention runs do not purge it directly (identity erasure executes through device erasure, which does).
- `docs/claude-program.md` was not edited (it belongs to the program worktree); record this checkpoint there at merge.

## Follow-ups

- Run the PostgreSQL and Playwright items above.
- Extend the erasure phase manifests with `ai_assistance_jobs` if the commitment should name it.
- Live provider behaviour under the 20 s/18 s timeouts is still unmeasured (c026 numbers predate the worker path).
