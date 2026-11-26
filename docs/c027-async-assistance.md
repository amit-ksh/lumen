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

## Verification of the merged tree (claude/program, test DB on 56441)

Run after the merge of `claude/ai-accuracy`; `alembic heads` shows the single head `0056_ai_assistance_jobs` (down_revision `0055_capture_segment_lifecycle`) and `MIGRATION_HEAD` matches.

| Check | Result |
| --- | --- |
| `pnpm api:generate`, `pnpm api:check`, `scripts/mg.py lint`, `pnpm format:check`, `pnpm test:client`, `pnpm build` | all clean; 398 client tests passed; 180 operations current |
| `test_async_assistance.py` | 15 passed (after fix 1) |
| `test_foundation.py` / `test_retention_storage.py` | 17 / 29 passed |
| `test_netsys_golden.py` | 3 passed |
| `test_assistance_api.py` / `test_volume_assistance.py` | 15 / 7 passed |
| `test_browser_wire_contracts.py` | 1 passed (after fix 2) |
| `test_signal_alerts.py` / `test_passive_identity.py` | 13 / 27 passed |
| `test_offhost_backup.py` | 31 passed, 1 skipped (real MinIO not configured) |
| device and positive erasure suites (8 files) | 46 passed |
| `test_identity_retention_binding.py` (PINS guard) | 7 passed; `ai_assistance_jobs` is not a hashed retention table, so no pin is needed |
| `pytest apps/api/tests` | 1096 passed, 1 skipped |
| `ai-eval --provider local --runs 3` / `--provider mock --runs 3` | PASS, 31 cases, citation 1.000, fabrication 0, forbidden 0, injection 0 |
| every faulty mock mode (10) | FAIL as intended; `slow` is skipped by design |
| `scripts/check_secrets.py` | exit 1, 72 findings, not a pass. They are detect-secrets heuristics on synthetic fixtures (test constants such as `synthetic-secret-key-not-real`, hex digests in goldens including `netsys_0043.json`, a generated validator property name `client_secret_ref`, the TOTP alphabet). No real credential seen; there is no baseline file, so a clean whole-repo pass is not achievable today. A follow-up should add reviewed allowlist filters. |

Fixes found by this run:

1. `AiAssistanceJob.request_facts` and `candidate` were plain `JSONB`, so SQLAlchemy stored Python `None` as JSON `null` (not SQL NULL). The worker's terminal update then violated `facts_cleared_when_terminal`, and the job stayed `running`. Both columns now use `JSONB(none_as_null=True)`.
2. `test_browser_wire_contracts.py` did not exercise the new `GET /incidents/{id}/assistance` operation; a call plus assertion was added.

Not run: the Playwright spec in `tests/app/analyst.spec.ts` (needs the app e2e harness).

## Deviations from the plan

- The model string returned by the provider is stored in a `model_version` column beside the candidate (the plan listed no such column) so a cached summary keeps its label.
- The eval harness keeps its provider timeout cap of 25 s and p95 limit of 20 000 ms (not loosened); a unit test asserts they stay consistent with the worker constants (deadline 20 s equals the p95 limit; cap between deadline and job budget) rather than being literally equal.
- Erasure purges the table as a side effect inside the erasure transactions; the sealed phase manifests and commitments are not extended with this table (a follow-up, listed in the ADR).
- Identity retention runs do not purge it directly (identity erasure executes through device erasure, which does).

## Follow-ups

- Run the Playwright item above.
- Add reviewed allowlist filters so `check_secrets.py` can pass.
- Extend the erasure phase manifests with `ai_assistance_jobs` if the commitment should name it.
- Live provider behaviour under the 20 s/18 s timeouts is still unmeasured (c026 numbers predate the worker path).
