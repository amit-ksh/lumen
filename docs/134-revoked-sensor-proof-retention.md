# Checkpoint 134 - Revoked sensor proof retention

[MG-066](22-issue-backlog.md) and [NFR-011](02-requirements-and-acceptance.md). This checkpoint implements the administrator API on the isolated branch with additive schema `0024_credential_retention`. The shared developer demo remains on schema0023.

Heartbeat receipts, source registration, source completion and accepted network events each keep a composite foreign key to the credential row. Erasing that row would break historical evidence. The migration allows the token HMAC and key fingerprint to be cleared together from an eligible revoked row, with a tenant-bound link to the erasure receipt. Credential ID, sensor ID, actors, timestamps, revocation rationale and all four reference paths are retained. The database requires a current credential to retain both proof fields. [Sensor credential contract](adr/ADR-0014-sensor-credentials-and-heartbeat-contact.md)

## Administrator API

- PATCH `/api/v1/retention-policy` with `revoked_credential_days`, the expected version, and a rationale. Use a whole number from 1 to 3650 or null to disable it. An omitted period keeps its current value. Existing policies start disabled for this class, and the source and browser-session durations can still be configured independently.
- GET `/api/v1/retention-credentials` reports the current policy version, revocation cutoff, bounded count and whether further rows are eligible. The cutoff uses server time and 24-hour days. Eligibility begins when the recorded revocation is at or before the cutoff.
- POST `/api/v1/retention-credential-runs` with a fresh operation UUID and current policy version. Under the tenant writer lock, the server selects up to 100 eligible credentials and clears their proof material. The erasure, receipt and audit event commit together. The receipt contains a count and approval facts.
- GET `/api/v1/retention-credential-runs/{run_id}` reads the original receipt. Repeating the same operation and version returns the same receipt, including after a policy change. A different version conflicts. Each additional batch needs its own approval.
- Downgrade before configuration is reversible. Once a policy or proof-erasure receipt exists, the migration refuses downgrade. The offline checker blocks candidates with this receipt class until it can verify the receipt and each retained row's proof-erasure binding. Archived copies follow their own recovery and retention controls.

## Verification

- The five credential-retention API cases cover the one-microsecond age
  boundary, independent policy periods, all four historical references,
  original heartbeat, ingest and completion receipts, denied revoked
  authentication and valid current authority, a 100-proof batch,
  foreign-tenant isolation, a rejected active-credential erasure, an
  injected audit and deferred commit failures, prior upgrade and guarded downgrade.
- The first broader PostgreSQL run passed 198 of 202 cases. Two legacy
  heartbeat and two source-completion migration tests received a failure
  because ordinary credential reads eagerly selected a column absent
  from their historical schema. The mapper now defers the erasure
  marker in ordinary reads. The four affected cases passed on the
  corrected source in 15.68 seconds.
- Ten existing retention browser cases passed on desktop and mobile
  against the final schema0024 candidate in 48.1 seconds. The lab removed
  its owned resources. The 344 client cases, focused client rerun,
  web lint and production build passed.
- With 20,000 synthetic revocations, PostgreSQL planned the 101-row
  preview using `ix_sensor_credentials_erasable`. The measured execution
  was 0.153 ms for this isolated query.
- Ruff, formatting, strict mypy across 170 source files, OpenAPI and the
  regenerated 82-operation browser contract checks passed. Offline API
  wheel and source distribution builds passed. The pinned lockfiles
  are unchanged and the 83-package dependency consistency check passed.
- The shared schema0023 API readiness and dashboard both returned HTTP 200.

The corrected full PostgreSQL run passed all 202 cases in 459.06 seconds. A separate final run passed all five credential-retention API cases in 13.74 seconds, including the additional deferred commit failure. No tests failed or were skipped. The checkpoint scan found zero candidates across 30 changed source and contract paths, with generated additions checked alongside complete changed source files.

## Next

Complete restore coverage for credential erasure receipts and the retained credential markers. Compare receipt policy, actor, cutoff and count against trusted evidence, and bind the exact retained credential identities with their absent proofs. Then add Settings and rehearse coordinated schema0024 promotion. Heartbeat and rate-bucket retention, the other MG-066 lifecycle classes, MG-067/103 managed recovery, and broader integration and release gates remain required.
