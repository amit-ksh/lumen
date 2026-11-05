# Deterministic synthetic seed checkpoint

Concurrency update: [checkpoint 43](43-source-completion-watermarks.md) replaces
blocking seed advisory-lock acquisition with bounded nonblocking polling. It waits
at most 30 seconds, reports safe `seed_busy` on exhaustion and writes no bundle or
domain data before acquiring the same serialization lock. Database lock timeouts
remain unchanged. PostgreSQL tests cover contention beyond a 20ms lock timeout,
one durable concurrent delivery and a deadline that leaves the transaction usable.

Subsequent data phase: [baseline publication checkpoint](37-baseline-publication.md) adds `baseline-v1` while retaining this original private credential bundle. Baseline-pending statements below describe the initial checkpoint; ingestion/events/alerts/incidents and real UI remain pending.

MG-014 local bootstrap, with MG-015 and current FR-001/002/008/018/019/020, NFR-001/004 evidence. This initializes the existing authentication/inventory/sensor domain. Baseline/event/alert/incident seed phases and the full app remain pending; all [feature commitments](28-implementation-roadmap.md) are retained.

## Inspection and design

Inspected AGENTS.md, clean `fabe36c`, manifests/locks/migrations, current services/tests, scenario/profile/identity contracts, target settings, task launcher, ignore rules and provisioning/audit/credential services. Previous checkpoint has 239 passing tests and the environment doctor passes all 13 checks. Used scenario and database-auth skills. [ADR-0015](adr/ADR-0015-deterministic-local-demo-provisioning.md) records the plan: stable fictional identities, random secrets, private exclusive delivery before database commit, marker-bound safe retries and no overwrite/reset of operator work.

New modules in `apps/api/src/mediguard_api/demo/` implement bundle contracts, provisioning, CLI gates, private filesystem checks and the marker model. Alembic `0006_demo_seed.py` adds the phase marker; earlier migrations are unchanged. Trusted internal inventory/sensor helpers accept deterministic IDs/prepared token with proof validation; strict HTTP schemas still reject those fields. `scripts/mg.py seed-demo` now invokes the explicit CLI. No API startup hook seeds data.

## Seed contents

| Resource | Initial data |
|---|---|
| Tenant | `synthetic-lab` — MediGuard Synthetic Lab |
| Users | `admin`, `analyst`, `viewer`, corresponding server roles; independently generated passwords |
| Segment | `lab-segment-a`, explicitly fictional fixture scope/no live coverage |
| DEV-PM-01 | Patient Monitor Demo, static `192.0.2.11` |
| DEV-IP-01 | Infusion Pump Demo, static `192.0.2.12` |
| DEV-VENT-01 | Ventilator Demo, static `192.0.2.13` |
| Sensor | `fixture-sensor-01`, Replay Sensor 01, `fixture` mode/interface label, generated one-time bearer credential |

Reviewed UUIDv5 namespace yields stable tenant/user/segment/device/mapping/revision/sensor/initial-credential IDs across fresh databases. Passwords and token nonce remain cryptographically random; the DB stores Argon2id hashes/token HMAC only. Mapping configuration uses explicit synthetic epoch `2026-11-04T00:00:00Z` covering the supplied fictional fixture times. Sensor enrollment/credential creation use actual server time. The seed creates no heartbeat, flow, event, alert or clinical behavior. A seeded unknown sensor is not a simulated live collector.

## Run and credential handling

From the repository root, after infrastructure and current migrations:

```powershell
python scripts/mg.py db-migrate
python scripts/mg.py seed-demo
```

The CLI requires `APP_ENV=development`, `DEMO_MODE=true`, AI off, configured session/sensor secrets and the named loopback PostgreSQL developer target: `mediguard` user, `mediguard_dev` DB, port 5432, actual `public` schema. Reject remote hosts, alternate targets/query options and test/demo/production deployment environments. Internal PostgreSQL tests use fixture-owned schemas, not a CLI target override. `DEMO_SEED` does not trigger automatic startup behavior; this is an explicit manual task.

Generated credentials are written exclusively to ignored `data/generated/local-demo/credentials.json`. Output contains status/path and synthetic provenance only, never passwords/token/DSN. The file is the initial local delivery, not a public retrieval endpoint or current credential inventory. Do not paste it into chat, issues or commits. Operator changes/rotation/revocation can invalidate initial values; rerunning seed does not reset them. Browser login UI is still pending; the actual API supports the seeded accounts.

Python 3.13 creates a restricted Windows directory atomically with mode 0700; a read-only PowerShell verifier checks current ownership, protected DACL and grants limited to owner/current user plus SYSTEM/Administrators. POSIX checks owner and exact 0700 directory/0600 file modes. Reparse/symlink and hard-linked files, unsafe existing directories, oversized (>16 KiB) or malformed bundles and target/proof mismatches fail closed. Existing permissions/files are not silently repaired. Local administrators/SYSTEM and same-user processes are outside this storage assurance; the file is plaintext protected by OS access controls, not encryption.

## Retry and failure semantics

A transaction-scoped advisory lock serializes cooperating seed commands. Before changing domain rows, persist/fsync the complete exclusive bundle. The same DB transaction creates all resources, minimized audit entries and a tenant/phase marker bound to bundle ID/digest/epoch. If commit fails or its response is lost, retry the same command/bundle; an existing complete marker returns `already_applied`, without reissuing secrets or restoring names/roles/mappings/revoked tokens. Re-read bundles are fsynced before a new DB application. No post-commit file rewrite is required.

Missing/corrupt/insecure/wrong committed bundles and partial existing demo state are conflicts, not reasons to overwrite or regenerate. A partially written file/storage failure before application leaves no partial DB seed and may require operator repair; no force/reset command exists. Lost committed credentials require authorized recovery/rotation, not seed reconstruction. Hardware/power-loss durability and private-file backups remain operational gates. Later data-only baseline phases must use explicit versioned provisioning while retaining the original credential delivery and operator changes.

## Verification and limitations

Private filesystem/contracts: 20 tests passed initially, including actual native Windows ACL checks, literal paths, overwrite/hard-link/size rejection, redaction and environment/target gates; the final suite also includes a generic CLI error test. PostgreSQL seed suite initially passed 13 cases, then added a marker-phase reuse case. Prior migration test preserves sensor credential/receipt/audit across the marker upgrade. **Final `python scripts/mg.py test-db`: 275 passed in 190.79 seconds, including 142 real PostgreSQL tests; none skipped.** Ruff check/format (80 files), strict mypy (48 sources), API wheel/sdist and locked Python dependency audit passed. Wheel inspection confirms both seed CLI and Windows verifier are packaged. Final source/link/diff results are in the [state ledger](implementation-state.md).

Actual local execution: explicit migration to `0006_demo_seed` passed; first `seed-demo` returned `created`, repeat returned `already_applied`, printing status/path only. API restarted as process 29256; all 13 doctor/service checks pass. Live HTTP authenticated admin/analyst/viewer from the private bundle and each fetched exactly three devices. Initial sensor last-seen was null, proving seed did not invent contact. A separate explicit synthetic heartbeat verified the delivered bearer and returned 200/contact-only with unverified coverage caveat; this smoke contact is not a running collector or flow capture. The private credential path is Git-ignored. No remote CI, push or deployment occurred; unchanged frontend checks remain earlier prototype evidence.

An initial Set-Acl draft required a privilege unavailable on this host; replaced it with native Python restricted creation and read-only verification. The Python child process inherited a cross-version PowerShell module path; the verifier now loads its own built-in modules from its host directory. Permission checks stayed enforced, and no host privilege, execution policy, existing ACL or test was weakened. See [Python's documented Windows mkdir behavior](https://docs.python.org/3.13/library/os.html#os.mkdir).

Review also removed a draft marker constraint that would have tied the initial bundle to only one phase. Markers are unique by tenant/phase, with bounded phase names, so future explicit baseline phases can reuse initial delivery without secret resets. The phase reuse test verifies this schema behavior; it does not claim baseline seeding is implemented. No applied shared/developer migration was rewritten.

The real PostgreSQL tests are separate from dev storage. Frontend browser/accessibility checks are unchanged earlier evidence; actual UI/ingestion/detection, baseline seeds, clean-machine/remote CI, backup/restore, independent review and release gates remain pending. No patient/customer traffic or capture was used. Passing tests do not establish zero defects, clinical safety, production readiness or compliance.

Next: remaining CP5 baseline schema/initial synthetic baseline phase and typed client prerequisites, then MG-030–037/090–092 strict profile/source sessions/replay/ingestion/forwarder/durable evaluation. Real login and light Hugeicons resource screens remain retained work. `zeek-replay` and `forwarder` still fail honestly until implemented.
