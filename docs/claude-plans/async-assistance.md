# Plan: asynchronous, cached AI assistance (Opus design, 25 Nov 2026)

Status: designed; implementation waits for the codex/mg098-volume merge (migration and ADR numbering).
Source: Opus Plan agent, read-only at dc400ac. Owner decisions are recorded at the end.

## Findings
- `post_bounded` hardcodes `httpx.Timeout(read=5)`, although the total deadline is 20 s (ADR-0050).
- `prepare` needs a user AuthContext, so the worker can't re-read evidence by itself.
- The detection worker is one synchronous loop; a 20 s provider call would stall detection and erasure.

## ADR-0063 "Asynchronous cached assistance" (confirm the number after the merge)
- The worker path gets a provider deadline of 20 s (connect 3, read 18), a job budget of 30 s and a 45 s lease.
- The request path keeps its 5 s transaction timeout and makes no provider call.
- The cache is derived data: re-validated on every read, purged on expiry and erasure.
- Links: ADR-0008, 0042, 0044, 0050, 0056.

## Schema: `00NN_ai_assistance_jobs` at the post-merge head
`down_revision` = `db.MIGRATION_HEAD`; bump MIGRATION_HEAD in the same commit.

Table `ai_assistance_jobs`:
- Columns:
  - `id`; `tenant_id` (FK, NOT NULL); `incident_kind`, `incident_id`
  - `facts_sha256`, `provider`, `model`
  - `policy_version` (sha256 of POLICY plus the Candidate schema version)
  - `state` CHECK pending|running|succeeded|rejected|failed
  - `reason`, a closed CHECK: the Reason literals plus superseded, expired, lease_lost
  - `attempts` (at most 2), `lease_token`, `lease_until`, `available_at`
  - `request_facts` jsonb (nullable), `candidate` jsonb (nullable)
  - `created_at`, `updated_at`, `expires_at` (default created + 24 h)
- UNIQUE(tenant_id, facts_sha256, provider, model, policy_version); inserts use ON CONFLICT DO NOTHING.
- Index on (tenant_id, state, available_at).
- CHECK: `candidate` is non-null only when succeeded. CHECK: `request_facts` is null in every terminal state.
- `candidate` holds the validated Candidate only, never raw model output.

## Worker: `scripts/mg.py ai-worker`, separate from worker-follow
- Exits 0 at once when `build_provider` returns None.
- Concurrency: semaphore 2 (max 4), and at most 1 running job per tenant.
- Each job runs in three steps:
  1. Claim transaction: FOR UPDATE SKIP LOCKED on pending or lease-expired rows, then commit.
  2. Outside any transaction: `assist()` under `asyncio.timeout(30)`. `post_bounded` gains a `read_timeout` parameter; the worker passes 18.
  3. Finish transaction: check the token and lease, otherwise `lease_lost`. Write succeeded+candidate or rejected/failed+reason, and clear `request_facts`.
- Retries: none for timeout, invalid_output or unsupported_claim. One retry for rate_limited or unavailable, at 30 s ± 20% jitter.
- Crashed jobs are reclaimed once the lease expires; the attempts cap still applies.
- When an incident gets a new digest, its older pending rows become failed/superseded.

## API
- `POST /incidents/{id}/assistance`:
  - Analyst only, with the existing Origin/CSRF checks and budgets.
  - Returns the deterministic answer immediately.
  - If AI is enabled, it enqueues idempotently and returns `generation:{state, reason}`; a cached success renders immediately.
- `GET /incidents/{id}/assistance?kind=`:
  - Poll only: re-prepares under the user's authority and never enqueues.
  - Budget: 60 per user, 600 per tenant.
- Every read runs `validate_candidate(candidate, current_facts)`. On mismatch it returns the deterministic answer with `stale_evidence`, which also protects restores.
- Authorization: another tenant's incident returns 404, a viewer gets 403, and every query filters on tenant_id.
- AI disabled: `generation.state="disabled"`, no rows written and no egress.
- Assistance schema_version 2; regenerate the client.
- The eval harness keeps calling `assist()` directly and reuses the worker timeout constants (tested equal).

## UI (`assistance-panel.tsx`)
- States: deterministic → "AI summary generating…" (role=status, aria-live=polite) → upgraded or unavailable (fixed text per reason).
- Never move focus or overwrite drafts. Keep the "AI-generated investigative assistance - verify against source evidence" label and the "Show deterministic explanation" option.
- Polling backoff 2/3/5/8/10 s, stopping at a terminal state or after 60 s. Pause while hidden, abort on unmount.
- No spinner under reduced motion. No verdict wording.

## Retention and erasure
- Rows past `expires_at` are deleted in a retention phase.
- The positive-evidence, signal, identity and device erasure flows purge the tenant's rows in their own transaction and include it in the phase commitment.
- `backup-offhost` excludes this table's data, and the restore drill asserts the table is empty.

## Tests
- Tenant isolation 404, viewer 403.
- Concurrent POSTs give one row; a replay is served from the cache with no provider call.
- Lease reclaim and the attempts cap.
- Disabled by default: nothing is constructed and `ai-worker` exits.
- 20 s stall gives timeout. A fabricated ref is rejected and the planted marker is absent from the DB.
- `rate_limited` gets exactly one retry.
- Superseded, `stale_evidence`, erasure purge, and an empty table after restore.
- No raw output in logs.
- Vitest UI states and poll stop; Playwright plus axe; reduced motion.

Gates: ruff, mypy, pytest including DB tests, the local/mock/faulty evals, eslint/tsc/web tests, axe, api-check, the secret scan and the build.

## Owner decisions (25 Nov 2026)
1. Evidence for the worker: **A**. Store the minimized `request_facts` briefly in the job row, tenant-scoped, wipe it on completion and exclude it from backups.
2. Upgrade: **a button**. A polite notice says "AI-assisted summary available" and the analyst clicks "Show AI summary". The text never changes under the reader.
3. Defaults the owner did not override: 20 s/30 s budgets, 24 h expiry, concurrency 2, at most one retry, for rate_limited/unavailable only.
