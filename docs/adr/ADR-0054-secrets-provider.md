# ADR-0054 - Secrets provider abstraction and key rings

- Status - Accepted for MG-102 local implementation ([checkpoint c004](../c004-secrets-provider.md)).
- Date - 2026-11-23.
- Requirements - NFR security (secrets handling), [threat model](../10-security-threat-model.md), [CI gates](../26-ci-cd-and-quality-gates.md).
- Related - sensor credential hashing (`sensor_credentials.key_id`), session proofs, ADR-0059 boundary.

## Decision

Secrets may be supplied through explicit references (`*_REF`) in addition to the existing direct environment names, which keep working. A reference resolves once at settings load through a `SecretSource`. Setting both a value and its reference is refused.

| Scheme | Form | Rules |
|---|---|---|
| `env` | `env:NAME` | Explicitly named upper-case variable only; no prefix or wildcard lookup. Empty is missing. |
| `file` | `file:/abs/path` | Absolute path, no `..` segment, regular non-symlink file, at most 64 KiB, UTF-8, one trailing newline stripped. On POSIX any "other" permission bit refuses the file. |
| `lab-kv` | `lab-kv:path#field` | OpenBao/Vault-compatible KV v2 over HTTP. Lab only (`APP_ENV` development or test), loopback address only, no redirects, 3 s timeout, 64 KiB response cap. Its token is itself an `env:` or `file:` ref and never a `lab-kv:` ref. |

Covered secrets: `DATABASE_URL`, `SESSION_SECRET`, `SENSOR_TOKEN_PEPPER` and their previous keys (`*_PREVIOUS`, `*_PREVIOUS_REF`). <!-- pragma: allowlist secret -->

### Key rings

A ring holds one current key and at most one previous key with a mandatory timezone-aware deadline (`*_PREVIOUS_UNTIL`, at most 31 days ahead at startup). After the deadline the previous key stops verifying without a restart.

- **Sensor tokens.** The token MAC and stored hash use the pepper. `sensor_credentials.key_id` (an HMAC of the pepper) names the key that stored the hash. Authentication accepts a credential whose `key_id` matches the current key or the in-grace previous key, and compares the stored hash under that key. Credentials on the previous key report `rotation_required`. New credentials always use the current key. After retirement, old tokens fail the MAC check and are refused (401); operators re-issue credentials through the existing rotate-token flow during the grace period.
- **Sessions.** Locate, stored-hash comparison and CSRF verification try the current then the in-grace previous secret. New sessions use the current secret. Values derived but not stored (pagination cursors, investigation intents, evidence aliases) use the current secret only, so rotation invalidates them; they are short-lived.
- No migration is needed.

### Secrecy

Values are `SecretStr`; `KeyRing`, `SecretResolver`, `LabKvConfig` and `SecretRef` override `repr`. Errors name only the scheme and a fixed reason, never the target, content, response body or token. Secrets do not appear in health or OpenAPI output (tested). Settings errors keep `hide_input_in_errors`.

### CLI

`python scripts/mg.py secrets-rotate --dry-run|--apply [--retire] [--grace-hours N]` edits the local ignored `.env`: it generates new `SESSION_SECRET` and `SENSOR_TOKEN_PEPPER`, moves the old values to `*_PREVIOUS` with a deadline, and writes atomically. It prints actions only, never values. Entries managed by a `*_REF` are refused; rotate those in the provider and set the previous ref by hand. `--retire` removes the previous entries.

## Consequences and limits

- Windows cannot enforce the world-readable check through `os.stat` (mode bits are synthetic) and ACL inspection is not implemented. The policy is enforced on POSIX and unit-tested through an injected `stat`; on Windows operators must restrict the file ACL themselves. This is a documented gap, not a claim.
- `env:` reads the process environment, not the `.env` file; use direct names for `.env` values.
- Rotation re-issue of sensor credentials is manual per sensor.
- The optional lab service (`infra/compose/lab-secrets.yaml`, profile `lab-secrets`, OpenBao 2.4.0 pinned by tag and digest, dev mode, loopback-published) never starts by default and holds synthetic values only.
- Gated, not built: managed vault, HSM/KMS, automatic rotation, secret encryption at rest for other tables (F6 MFA secrets will consume this layer).
