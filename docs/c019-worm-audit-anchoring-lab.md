# c019 - WORM audit anchoring in a local lab (F9; MG-088; NFR-012; ADR-0055)

**Local lab; independent custody gated.** Managed WORM, independent custody of the bucket and keys, and a timestamp authority are not built or assessed. Scope: a pinned object-lock MinIO Compose profile, migration `0051_audit_anchors`, signed chain-head anchors, an independent verifier, `GET /api/v1/audit/anchors`, `anchor_status` on `/audit/verify` and an anchor status block on the Audit page. See [ADR-0055](adr/ADR-0055-worm-audit-anchoring-lab.md), [ADR-0034](adr/ADR-0034-local-audit-verification.md), [ADR-0054](adr/ADR-0054-secrets-provider.md) and [R-043](12-risk-register.md).

## Built

- **Store**: `infra/compose/lab-worm.yaml`, profile `lab-worm`, MinIO RELEASE.2026-10-23T20-06-51Z pinned by digest (`cgr.dev/chainguard/minio@sha256:0d9960968d14...`). The upstream `minio/minio` and `quay.io/minio/minio` images are no longer pullable (checked), so the Chainguard build is the pin; there is no usable versioned tag, so the digest is the immutable pin. Credentials are required from the environment (F8 refs), tmpfs data, loopback port 19000, no restart. Re-pinned in T2 (B7) from a build released 2026-11-23 to the 2026-11-08 build of RELEASE.2026-10-23T20-06-51Z (17 days old at pinning; `minio --version` confirmed; container health endpoint returned 200 on a throwaway project; the object-lock anchor flow was not re-run against it).
- **Client**: `anchoring/store.py`, SigV4 over `httpx` (no new dependency), loopback-only endpoint, write-once `If-None-Match: *` puts with `COMPLIANCE` retention, version-addressed reads, listing and delete-by-version. Credentials are secrets, never in repr or errors.
- **Migration `0051_audit_anchors`** (head confirmed `0050_sensor_certificates`): append-only table with UPDATE/DELETE/TRUNCATE-refusing triggers; downgrade refuses while rows exist.
- **Anchoring**: `scripts/mg.py audit-anchor [--tenant-slug S] [--init-bucket] [--loop-seconds N]` (loop off by default). Refuses on any chain failure, a head behind the latest anchor or a conflicting hash; per-tenant advisory lock; idempotent (`unchanged`); adopts its own orphaned object after a lost row. Ed25519 via `cryptography`, key from `AUDIT_ANCHOR_SIGNING_KEY_REF`.
- **Verifier**: `scripts/mg.py audit-verify-anchor [--public-key-file F] [--no-db] [--tenant-id ID]`. Bucket alone: signatures, tenant, index/key agreement, contiguity, hash links, strictly increasing sequence, overwrite attempts. With the database: history rewritten, truncated chain, anchor row/bucket agreement. Falls back to bucket-only when the database is unavailable.
- **API/UI**: `GET /api/v1/audit/anchors` (admin, newest 50, no parameters), required `anchor_status` on `/audit/verify` (database record only; the API never contacts the bucket). Audit page anchor block with the local-lab label, neutral language, no device advice. OpenAPI and client regenerated (167 operations).
- **Outage**: anchoring failures report `anchor_store_unavailable` (exit 3) and write nothing; no request path depends on the store.

## Not built or limited

Independent custody, managed WORM, RFC 3161 timestamps, automated signing-key rotation (a file of several public keys is accepted), anchoring of chains beyond the 10,000-entry verification bound, a worker-managed schedule (the loop flag only), per-event anchoring (point-in-time only), a bucket probe in the API.

## Checks run

Sequential; database tests used the test database on port 55441.

- Real MinIO: the pinned image was pulled, started with the `lab-worm` profile (127.0.0.1:19000, throwaway credentials from the environment) and `test_minio_object_lock` ran against it and passed (overwrite refused by `If-None-Match`, delete of the locked version refused, original readable). `mg.py audit-anchor --init-bucket`, `audit-anchor` (anchored, then `unchanged`) and `audit-verify-anchor` (with the database, `--no-db`, an unreachable database, and an unreachable store giving exit 3) were also run by hand against it and the dev lab database. The container and its network were removed afterwards.
- `tests/integration/test_audit_anchors.py` (19: idempotent signed anchoring and retention, refusal on an invalid or backwards chain, adoption after a lost row and conflict refusal, consistent rewrite detected while local verification is fooled, truncation, signature/payload/unknown-key/malformed tamper, missing and replaced anchors, overwrite attempt, bucket-only verification, fake object-lock refusal, the real-MinIO lock test, API anchor status and cross-tenant reads with 403 for viewer/analyst, no-anchor shape, outage not blocking a heartbeat, exit codes, signing-key format, append-only triggers and migration down/up with downgrade refusal) and `apps/api/tests/test_anchor_store.py` (12): 31 passed.
- Regression: `test_audit_api`, `test_audit_boundaries`, `test_audit_contracts`, `test_tenant_isolation_sweep` and `test_netsys_golden` (unchanged) all pass. `pytest apps/api/tests packages/contracts/tests apps/forwarder/tests`: 1209 passed, 1 skipped (POSIX mode bits), 3 failed, the same tracked pre-existing failures (two OpenAPI count/expiry pins and the worker follow test).
- Browser: `python -m scripts.app_e2e tests/app/audit-anchors.spec.ts` (desktop and mobile): 12 passed, axe clean for the none, current, behind, truncated and mismatch states and the read-failure state. The first run failed because the status block was not yet mounted; fixed.
- `ruff format --check` clean; `ruff check` shows only the two existing findings outside this change; `mypy` shows no finding in the new or changed modules (existing findings elsewhere); `pnpm typecheck`, `pnpm lint`, `pnpm format:check`, `pnpm api:check` pass; `pnpm test:client` 377 passed (two audit verification fixtures gained `anchor_status`).

## Risks and follow-ups

[R-043](12-risk-register.md). Follow-ups: independent custody and a second verifier host, an RFC 3161 timestamp authority, signing key rotation, a worker-managed schedule and alerting on anchor age, wire samples for the new browser operation, anchoring beyond the 10,000-entry bound.
