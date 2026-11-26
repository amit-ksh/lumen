# c004 - Secrets provider (MG-102, F8)

Decision: [ADR-0054](adr/ADR-0054-secrets-provider.md). Plan: `docs/claude-plans/features.md` F8. No migration.

## Scope delivered

- `mediguard_api.secretstore`: `parse_ref`, `SecretResolver` (env, file, lab-kv), `KeyRing`.
- Settings: `*_ref` for `DATABASE_URL`, `SESSION_SECRET`, `SENSOR_TOKEN_PEPPER`; `*_PREVIOUS[_REF]` and `*_PREVIOUS_UNTIL` for the two rotating keys; `LAB_KV_ADDR`, `LAB_KV_TOKEN_REF`, `LAB_KV_MOUNT`. Existing names unchanged. <!-- pragma: allowlist secret -->
- `SensorProofs` and `SessionProofs` take an optional previous key and deadline; the factory wires them from settings. `authenticate_sensor`, `project_sensor` and session resolve/revoke use ring-aware helpers.
- `scripts/secrets_rotate.py` and `mg.py secrets-rotate --dry-run|--apply`.
- `infra/compose/lab-secrets.yaml` (profile `lab-secrets`, never default) with OpenBao 2.4.0 pinned by tag and digest.

## Tests added

`apps/api/tests/test_secret_sources.py` (parsing, traversal, oversize, missing, permissions via injected stat, symlink, lab-kv mocked with `httpx.MockTransport`, loopback-only, redirect refusal, redaction in repr/logs/errors, settings compatibility), `test_key_rings.py` (ring grace, sensor token across pepper rotation and retirement, session rotation, health/OpenAPI secrecy), `test_secrets_rotate_cli.py`, and `tests/integration/test_secret_rotation_api.py` (PostgreSQL: heartbeat with old token during grace, 401 after retirement; session cookie across grace and retirement).

## Verification

Commands actually run (Windows, repo `.venv`, test DB `.env.test` port 55441):

- New tests: `pytest apps/api/tests/test_secret_sources.py test_key_rings.py test_secrets_rotate_cli.py` -> 54 passed, 1 skipped (real POSIX mode-bit test, skipped on Windows).
- PostgreSQL scoped: `pytest --require-postgres tests/integration/test_secret_rotation_api.py test_sensor_api.py test_auth_boundaries.py test_sensor_constraints.py` -> 53 passed.
- `pytest apps/api/tests` (non-DB, one known-stale test deselected) -> 885 passed, 1 skipped, 2 failed. Both failures are unrelated to this change and not caused by it (no routes or auth behavior changed; `pnpm api:check` reports current): `test_openapi_contract.py::test_machine_expiry_is_documented_only_on_source_bound_operations` (route-set drift from earlier retention routes) and `test_worker_cli.py::test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages`. Also deselected: `test_checked_schema_matches_current_factory_and_all_operations_classified` (hardcoded 105 operations, schema has 117). These are recorded as follow-ups for fix pass T2.
- `ruff check`, `ruff format --check` (400 files), `mypy` strict (194 source files): clean.
- `pnpm api:check`: openapi_contract current; browser_contracts current (108 operations). No API surface change.
- `mg.py secrets-rotate --dry-run` against the local `.env`: printed planned actions only, wrote nothing.
- `docker compose -f infra/compose/lab-secrets.yaml --profile lab-secrets config`: valid; without the profile/token it refuses to start. The container was not run.

## Limits

Windows ACL checks are not implemented (see ADR). The lab OpenBao container was not started in this checkpoint (Docker image manifest verified only); the lab-kv client is verified against a mocked transport. No managed vault, KMS or HSM was assessed.
