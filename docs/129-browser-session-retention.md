# Checkpoint129: Expired browser session retention

[MG-066](22-issue-backlog.md) and [NFR-011](02-requirements-and-acceptance.md) require configurable retention with verifiable deletion. This checkpoint adds the browser-session class to the administrator API on the isolated retention branch. It builds on [ADR-0011](adr/ADR-0011-development-and-session-topology.md) and the versioned policy in [ADR-0045](adr/ADR-0045-source-retention-state.md).

## Eligibility and receipts

- Migration `0023_browser_session_retention` leaves the session duration unset on all existing policies. An administrator can PATCH `/api/v1/retention-policy` with `expired_session_days`, the current version, and a rationale. An integer from 1 to 3650 opts in. Explicit null disables the class. An omitted duration retains its current value. Source retention remains independently configurable.
- GET `/api/v1/retention-sessions` reports the cutoff, how many are eligible in the next 100-row batch, and whether more are eligible. An unset policy returns a null cutoff. The preview is informational and contains no session identifiers.
- POST `/api/v1/retention-session-runs` takes the reviewed policy version and a fresh operation UUID. The server recomputes eligibility under the tenant writer lock. The latest of absolute expiry and recorded revocation must be at or before the server cutoff, measured in 24-hour days. A revoked session with an unexpired deadline remains protected.
- One transaction removes at most 100 rows and records the count, exact policy revision, cutoff, administrator and audit action. GET `/api/v1/retention-session-runs/{run_id}` reconciles an uncertain outcome. Repeating the same operation and version returns its original receipt. A different version conflicts. Another batch requires a new approval.
- Existing login, logout and rotation entries retain their historical session references and original hashes. No table references a browser-session row as a foreign parent. The cleanup removes stored session hashes with the expired authority, and the receipt records no identifiers for the removed sessions.
- There is no cleanup scheduler or migration-time deletion. A rollback that would discard a configured duration or receipt is refused. Older backup copies retain their own data and remain subject to the recovery and retention procedures.

## Verification

- The selected Python run passed 94 tests in 266.52 seconds. It covered
  `test_session_retention.py`, source retention storage and API, recovery,
  authentication boundaries and portable recovery records. The six new cases
  cover opt-in and roles, exact cutoff and later revocation, 100-row batch bounds,
  same-intent replay and receipt lookup, simultaneous duplicate approvals, injected
  audit-insert and deferred commit failures, and schema0022 upgrade safety.
- `python -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts`
  passed all eight desktop and mobile cases with accessibility assertions.
  This checks the existing source-retention Settings workflow on schema0023.
  The isolated test lab removed its owned resources.
- The 342 client tests, web type check and lint, Next production build, offline
  API wheel and source distribution, Ruff, repository-wide mypy and generated
  contract drift checks passed. The Python dependency consistency check covered
  83 packages. Neither dependency lockfile changed.
- The checkpoint scan found zero secret candidates across the 27 changed
  files. It covered complete changed source files and the generated additions.
- The first test attempts exposed a fixture missing the new policy field,
  the wrong test URL for current-session reads, and the wrong expected status
  for an injected database conflict. These were corrected before the passing
  runs.
- The shared developer API readiness and dashboard endpoints both returned
  HTTP 200. The checkpoint runs used synthetic fixtures and disposable schemas.

## Next

The [Settings checkpoint](130-browser-session-retention-settings.md) implements the administrator browser journey. The [receipt recovery checkpoint](131-browser-session-receipt-recovery.md) verifies the receipt in an isolated restore. Coordinated application and database promotion remains next. Revoked sensor credentials, heartbeats, rate-bucket policy, derived evidence, closed investigations, historical configuration, saved predicates and audit lifecycle remain in MG-066. Managed archive custody remains MG-067/103.
