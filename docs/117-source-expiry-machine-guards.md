# Checkpoint117: Source-expiry machine guards and environment verification

Status: isolated machine guard increment; retention production remains disabled.
Base e43d04f on codex/mg066-retention. MG-066; NFR-011; FR-006/007/014/018/019;
NFR-003/004/006/012. Read [MG-066-D1](mg066-retention-plan.md),
[ADR-0045](adr/ADR-0045-source-retention-state.md) and the explicit receipt-lifetime
amendment in [ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md).
No feature commitment is removed and the full goal remains active.

## Docker recovery and running application

The user asks to recreate containers after reinstalling Docker. Actual inspection
shows the previously recovered containers already exist and are healthy. Preserve
rather than duplicate them: developer PostgreSQL5432, isolated test PostgreSQL55432
and the approved local SIEM receiver9200. Exact IDs, pinned images and named mounts
match the preceding checkpoint. The developer volume, receiver data/secrets and
unrelated stopped Cable MongoDB are unchanged. No container, volume, secret,
schema or demo seed is recreated by this increment. Native API8000/web3001 and
schema0020_note_formats are ready. All13 doctor checks pass in2.33s. Private .env,
.env.test and local demo credential hashes and the existing stash match.
External AI remains disabled. No provider credential or real traffic is used.
The original recovery and point-in-time data limitation remain in
[checkpoint110](110-docker-reinstallation-recovery.md).

The original full functional native gate has now finished successfully:
1946 passed,4 capacity deselected, zero failures/skips,5267.36s pytest and5305.77s
driver. This is the unchanged main source bc6c094; it does not qualify the new
retention branch or capacity/browser/full release. Terminal JSON/log/XML are
D:/personal/apps/mediguard/artifacts/checkpoint115-native.*. Session92270 is done;
do not restart it from stale continuation instructions. Current environment proof
is in that checkout's checkpoint117-environment.json and environment-doctor.log.
Main source still matches bc6c094 and schema20 while development stays isolated.

## Implementation and reproduction

All15 states/operation reproduction cases initially return200 despite a persisted
expiry run. Preserve checkpoint117-red JSON/log/XML. Add one shared tenant/source
lifecycle guard after existing ownership checks, and on registration's existing
owned-identity path before receipt/conflict handling. Source/completion GET,
completion POST and ingestion already call owned_source, so no second authority
system or duplicated per-route lookup is needed. Current sensor authentication
holds its existing tenant writer lock, serializing a future authorized expiry
producer with retries. That producer remains unimplemented.

Any persisted run fences its identity, regardless of pending/failed/done, current
policy or clock. After current authentication/ownership, all five operations
return fixed410 source_expired with no-store and no Retry-After. Cross-sensor and
cross-tenant requests remain404; revoked credentials remain401. Lookup database
failure remains503, never an active-source fallback. Ingestion stops before row
normalization and old batch receipt lookup. Prior ACK semantics remain before
expiry, and an explicitly separate simulation ID still registers normally.

Forwarder maps410 directly to fixed source_expired without reading an untrusted
body, backoff, ACK, quarantine or checkpoint advancement. Restart cannot silently
re-register or invent a simulation ID. Actual PostgreSQL/HTTP tests compare all
domain tables and audit verification; legitimate denial-budget rows are excluded
from those snapshots. Test-only expiry rows establish guard behavior, not real
eligibility, pin safety or authorized deletion. A real loopback TCP API/worker
and actual CLI subprocess prove completed-checkpoint preservation and safe halt.

Per-operation OpenAPI410 ErrorEnvelope responses cover exactly the five machine
operations; total78 and browser69 operations remain. Generate OpenAPI and browser
TypeScript using the existing exporters, without manually editing generated files.
No browser retention setting, producer, worker deletion or read-side visibility
filter is enabled. Source/completion parent identities remain stored.

## Verification

The initial post-fix selection has65 passes and one fixture setup failure: its
private checkpoint parent directory is missing. Reuse ensure_private_directory
as the CLI does; preserve the failure. The real TCP/CLI confirmation then passes
one case in29.66s pytest/34.86s driver. The broader302-case selection then has
300 passes/two historical producer setup failures in1283.07s pytest/1298.57s
driver. All source-expiry, auth/tenant and real Forwarder TCP/crash cases pass.
The two historical tests deliberately downgrade to0011 and use the old producer:
its new owned_source call now correctly fails503 because retention tables did
not exist then. Keep the production missing-table behavior fail-closed. Extend
the existing historical-only legacy_input context to emulate the pre-retention
producer too, guarded by actual table absence. This changes no runtime guard or
migration/assertion. Review all six callers, including worker/window backfill and
refused-upgrade evidence; preserve the original failure report. Add actual
missing-table503/recovery tests on the current schema, not only a mocked DB
exception. Final confirmation passes41 cases in129.72s pytest/137.15s driver,
zero failures/skips: all six historical callers and35 current guard cases.
The historical patch is restored before current guard tests, which include
real missing-table503 and recovery200. These are300 initial passes plus41 scoped
confirmations, not a claimed single302-green run.

Full Python CI lint and292-file format checks pass. Strict runtime/script typing
passes160 files. Five OpenAPI tests and both generator current checks pass.
All337 clients, web type/lint/format and production build pass. The first pnpm
build reports nested host-shim Node22 warnings; do not call that a clean pinned
runtime acceptance. Explicit Node24.22.2 prototype sync and Next build then pass
in6.51s (cache warm), with no engine warning. No dependency pin/lock changes.
Frozen pnpm install succeeds194.35s after the offline cache miss; no bypass added.

Offline API and Forwarder wheel/source archives build successfully. All Python
wheel members with matching checkout sources compare byte-for-byte, including
source guard and Forwarder410 handling. Exact hashes are in ignored
checkpoint117-static-packages.json; this is not installed-wheel runtime proof.
Native tests use the already isolated loopback mediguard_test server, random
owned schemas and only this project's existing test credentials in child memory.
No .env or developer credential is copied into the isolated checkout.

Final inventory753 paths and602 document links verify, with eight protected
config/fixture/lock files and three Zeek patch hashes unchanged. Complete standard
secret scan746 files has zero findings; the final changed-file scan and exact
staged-byte checks are recorded before commit. Runtime/contract/package hashes
remain bound to the reviewed implementation. No migration or runtime source is
merged into main; only qualified documents are handed off after branch commit.

Files inspected include AGENTS, environment/implementation/ingestion skills,
setup/topology, current state/roadmap, retention plan/ADR/models, all machine
source callers, ingestion/transport/CLI/private storage, historical fixture and
its six callers, relevant contracts/tests, manifests/locks and actual services.
Changes reach the shared guard/callers, five route contracts/generated artifacts,
Forwarder transport, regression fixtures/tests and affected ADR/risk/traceability/
sprint/backlog/state documents. No existing source receipt is deleted.

## Remaining work

Continue MG-066 on this branch: actual complete/finalized coverage and all-terminal
work eligibility, server retention clocks, every evidence pin, all event/monitoring/
export/investigation/worker consumers, bounded atomic purge/audit, monotonic checked
explicit retry, full admin API/generated client and light Hugeicons Settings UI.
No merge or developer migration until the coherent slice is qualified. Every
later entity class in MG-066-D1 remains. MG-111/107/109 image remediation,
MG-075/084 external enablement and full browser/capacity/restore/independent release
gates stay open. No shared developer data is expired to demonstrate the feature.
