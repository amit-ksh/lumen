# 15 â€” Test Strategy and Verification Plan

## Test pyramid

- Unit: normalization, schemas, predicates, fingerprints, tenant helpers, audit hashing.
- Integration: API + PostgreSQL + migrations + forwarder; Zeek fixture to event; alert to incident workflow.
- E2E: browser login, inventory, alert review, note/status update, baseline approval.
- Security: auth, authorization, tenant isolation, injection, bounds, secrets, sessions/CSRF.
- Performance/reliability: large replay, duplicate replay, forwarder restart, DB restart, provider failure.

## Required backend tests

The separate pinned Linux resource profile is mandatory alongside the complete
functional gate. It retains two unchanged1000-record throughput/latency cases
and adds two [actual ENOSPC/CLI recovery cases](75-forwarder-disk-full-recovery.md)
after them. Its private4MiB tmpfs guard must pass before writes; no host filesystem
fill or mocked errno qualifies. CI supplies the mount and runs every case.

- Validation: missing/invalid endpoint fields, bad timestamp, negative counters, port range, oversized batch/body.
- Auth: absent/invalid/revoked sensor token, wrong role, expired session.
- Tenant: cross-tenant IDs and filters return no data and cannot mutate.
- Identity: static match, no match, ambiguous match and effective-date transition.
- Ingestion: duplicate batch, partial failure, retry, malformed line, rotation/checkpoint.
- Detection: every rule and near miss from `docs/07-detection-and-correlation.md`.
- Incident: status transition, notes, reopen, history preservation.
- Audit: valid chain, altered row fails verification, actor/resource fields correct.

## Required frontend tests

- Accessible navigation/focus.
- Empty/loading/stale/error/unauthorized/no-coverage states.
- Observed strings safely rendered (XSS fixtures).
- Role-based UI is not the authorization boundary.
- Baseline forms validate and explain rejected changes.

## Sensor/forwarder tests

- Fields/optional values for pinned Zeek release.
- Partial final JSON line and log rotation.
- API outage/retry/backoff.
- Restart from checkpoint.
- Duplicate sends.
- Invalid record quarantine and safe diagnostics.

## AI tests (P1)

- Hostname/metadata prompt injection.
- Unsupported claims rejected.
- Hallucinated device/IP/port rejected.
- Provider unavailable/timeout/rate limit.
- Oversized/invalid output schema.
- AI cannot invoke prohibited action or alter severity/status.
- No payload, secret, PHI or real-data fields in provider request.

## Traceability convention

Application browser tests use `python -m scripts.app_e2e` (or
`pnpm test:app`), an owned random schema in the separate test database, reviewed
packaged synthetic records, actual authenticated ingestion/replay/completion and
real fenced workers. Dedicated disposable setup accounts provision independent
journey identities through the actual user API. Keep production login/read/write
budgets enabled; do not clear counters, increase limits or seed normal developer
storage to make tests pass. Private test credentials are removed with the owned
schema. Child browser processes read only named runtime variables and explicit
test paths; unrelated provider credentials are never inspected or inherited.
Traces/video/login screenshots stay off; explicit post-login synthetic screens
and bounded geometry/read-count diagnostics provide visual evidence.

Use IDs in test names when practical: `test_FR006_duplicate_batch_is_idempotent`, `test_NET001_unapproved_peer_creates_alert`, `test_TH005_cross_tenant_incident_read_denied`. Maintain `docs/traceability-matrix.md`.

## Release gate

Session hardening adds real PostgreSQL held-head/session/user contention tests
for protected writes and real browser lifecycle/cross-tab checks. Headless
Chromium keeps background targets visible, so distinguish actual tab navigation
from explicitly modeled visibility signals. Capture only safe failure metadata,
never input values, cookies, headers or private response bodies. Negative
intercepted-response cases assert the HTTP status, supplied schema corruption,
one-request bound and resulting UI; reread JSON only when a value is actually
asserted, avoiding unnecessary CDP body-cache races. Preserve all business
assertions and original production budgets.

- All P0 requirements pass.
- No open Critical/High security defect affecting demo data or tenant boundaries.
- No accepted P0 risk without owner and rationale.
- Clean install/startup verified.
- Synthetic demo script passes twice, including duplicate replay.
- Demo limitations visible.
- Dependency, secret and container scans reviewed; SBOM generated.
- Known issues and capture limits documented.

Worker changes retain real lease expiry, current-token visibility, concurrent
claims, tenant fences, rollback, sensor fairness and source-finalization checks.
Idle-poll transaction count is a measured resource regression; a separate reader
must see the committed claim before consequence execution. SQL-expression caching
must never cache rows or tenant/time decisions. Test-environment representations
must omit ephemeral passwords/hashes; safe regression failures print no values.
Capacity characterization and post-commit targets remain distinct release gates.


## Functional and capacity verification profiles

The standard mg test/test-db commands select every non-capacity test. The
capacity marker selects four measured1000-record cases (two legacy and two
configured connection-volume runs) and the two real bounded Linux spool-ENOSPC
cases. The guarded image also runs the reviewed fixture
catalogue checks. This changes no assertion, dataset, worker count, production
limit or pass/fail threshold. Both
profiles are required: functional tests cover the complete application behavior;
the pinned Linux image colocates the same API/worker source with the isolated
PostgreSQL network namespace for hardware-dependent>=20 records/s and<=5s
conservative post-commit bounds. Do not call a functional-only run a full capacity
or release pass. CI runs the complete functional gate followed by the guarded
image's capacity gate without continue-on-error. Remote execution and runner
qualification remain unverified until actual CI evidence exists.

Direct functional command: uv run --locked --all-packages pytest --require-postgres
-m "not capacity". Capacity command/image ownership and exact environment profile
are in [checkpoint65](65-synthetic-pipeline-capacity.md) and the required bounded
/spool mount and storage cases in [checkpoint75](75-forwarder-disk-full-recovery.md).
Plain pytest still collects both profiles; the marker does not silently skip tests.

## Real loopback fixture forwarding

The ordinary functional profile also includes test_forwarder_tcp.py: five
reviewed synthetic fixtures through an OS-assigned127.0.0.1 Uvicorn socket,
production Forwarder HTTP transport, isolated PostgreSQL and continuous worker.
It checks heartbeat, receipt finalization, exact persisted logical identities,
fresh-UID rotation and authenticated event/evidence reads, with tenant fences.
Owned server/worker threads stop before schema cleanup. Durable instance restart
is not an OS process-crash proof. No mock bridge, packet/capture input, runtime
flag or new dependency is introduced. This correctness gate supplements the
existing loss/retry/quarantine tests and separate required capacity profile.
