# Checkpoint99: Safe investigation-note format API

Status: API/storage dependency locally implemented and verified; formatted UI remains next.

- ID/priority: MG-097/P1, retained richer incident notes
- Requirements: FR-015/016/018/019, NFR-003/004/006/007/012
- ADR: [ADR-0039](adr/ADR-0039-safe-formatted-investigation-notes.md)
- Dependencies: accepted human workflow/ADR-0029 and checkpoint98

Users need readable structured investigation annotations without changing the
meaning of old notes or weakening exact retries. This increment adds the format
storage/HTTP contract first; the real light Hugeicons composer/preview/rendering
follows as its next implementation dependency. The full feature and all retained
[roadmap commitments](28-implementation-roadmap.md) remain required.

## Implementation plan

1. Reproduce the missing HTTP Markdown format with a real PostgreSQL/API test.
2. Add migration0020 and ORM format check/default; preserve prior note/history/
   receipt/audit bytes and refuse lossy Markdown downgrade.
3. Add closed request/read formats, persist the marker, and preserve old plain
   canonical digests while binding Markdown intent to its format.
4. Exercise all kinds, roles/tenants/CSRF, original/changed retries, invalid and
   bounded content, SQL constraints, rollback, concurrent versions and migrations.
5. Generate contract/types/validators using the existing generators. Verify real
   wire coverage and current clients, static/format/build and actual browser
   regressions sequentially. Do not edit generated output by hand.
6. Inspect/preserve local developer data before any additive migration/restart;
   never reset/reseed private files/volumes. Record actual gates/scans/traceability,
   next issue IDs and a checkpoint commit.

## Privacy and completion

Same sensitive synthetic human annotations, tenant/actor ownership and bounded
retention apply. No packet content, external AI, raw HTML rendering, active links,
media requests or clinical/device actions are authorized. Source remains escaped
literal text until the UI dependency is implemented. This API increment is not
richer-note UI acceptance, production readiness or completion of MG-097.

Initial environment: clean checkpoint98 base b10d439; all13 local doctor checks
pass, schema0019, configured web3001. Preserved private hashes and user stash are
recorded in artifacts/checkpoint99-preservation-before.json. No initial live
acceptance job exists; the previous checkpoint's jobs are terminal. Actual new
results and next actions must replace this planning status as work progresses.

## Actual progress

The real HTTP/DB red case failed422 because body_format was not accepted. After
implementation, all six manual/network/sensor and admin/analyst roundtrip cases
pass in27.76s (driver33.89s), including original replay, representation-change
conflict and viewer reads. Additive migration0020 and a required persisted read
marker are implemented. Plain requests retain their exact prior canonical digest;
Markdown includes its representation. No server parser/dependency is introduced.

The initial lint-before-format attempt stopped on long lines, before tests.
Literal wrapping and the normal formatter correct that style issue; Ruff/format
pass. Exec72849 then ran the expanded real PostgreSQL compatibility, migration,
constraint, bounds, authorization, rollback and reused concurrency checks. All
other gates in the plan remain pending. The local developer schema has not been
migrated and no existing service/private file has been changed. Actual logs and
JUnit receipts are in artifacts/checkpoint99-*; no full feature acceptance claim.

Expanded selection:21 passes/one test fixture error in77.37s; the foreign account
must use lab-b. After that correction, the complete note/workflow/foundation/
schema-health selection passes all67 cases in216.96s. Migration preservation,
Markdown downgrade refusal, legacy digest bytes, concurrency and rollback pass.
Initial wire generation succeeded; its first check stopped at the old exact172
sample count after adding three request/response pairs. Updated178 samples pass
with every operation still required. No coverage exemption or assertion is removed.

The generator's defaultNonNullable inference incorrectly made optional AddNote
body_format mandatory in TypeScript while the actual schema/API permits omission.
Installed pinned generator source and its [official options](https://openapi-ts.dev/cli#flags)
confirm the cause. Setting defaultNonNullable:false follows OpenAPI required lists;
serialized NoteView keeps its explicitly required marker. Other adjusted defaults
were already optional in the runtime schema, including existing input fields,
Health.stage and SensorView.coverage_note. Types now match their actual required
lists; no runtime validator requirement is weakened. A typed omission
case and strict missing/unknown read-format checks pass with all306 clients.
Contract drift passes. Exec74612 continues static/format/build; broader functional,
actual browser, local migration/preservation and final scan/handoff remain.

All306 client checks, drift, full static/type/format and production build51.76s
pass in the confirmed-quality receipt; exec74612 is terminal. Full non-capacity
functional regression exec10630 is live against functional-source.json, with
standard JUnit output. No source edit or duplicate run should occur while it is
live. Local developer API/worker ownership was inspected by executable/repository/
task identity without printing command arguments; neither was stopped or changed.
All developer data/private files and schema0019 remain until later migration.

Full functional regression exec10630 is terminal:all1,432 selected non-capacity
cases pass in4,923.36s (driver4,971.6s), with four capacity cases deselected. The
standard JUnit receipt confirms zero selected failures/errors/skips. All405 source
hashes match functional-source.json. Private files and original stash remain
unchanged. No rerun of this terminal job is needed. Current next step is the
explicit additive developer migration with exact original-row preservation,
owned API/worker restart, native browser acceptance and final scan/docs/commit.

## Local migration and current browser acceptance

After the full functional pass, the first read-only developer preflight caught an
incorrect assumed username. Bootstrap/configuration confirm user mediguard and
DB mediguard_dev; no services or data had changed before that guard was corrected.
The verified loopback5432 development target was on0019 with no format column.
Only exact executable/task/creation-identity-checked API/worker roots were stopped.
Web3001, other app3000 and existing database containers were left running.

Migration0020 runs transactionally with lock/statement deadlines. All51 domain
tables' prior ordered PostgreSQL JSON row strings compare exactly before/after,
excluding only the newly added format field. SHA256/count receipts accompany that
exact comparison; no reset/reseed. The one prior note is explicitly plain_text.
Model drift is zero. New owned API/worker launchers11528/24452 use locked existing
tasks and sanitized AI-disabled runtime values; inspect identity before any later
process action. Private files remain unchanged.

Actual public readback proves76 API/67 browser operations, required persisted note
format, optional plain request default and anonymous notes401. The original
existing developer note's pre-format canonical proof matches under the unchanged
repository session key. All13 migrated readiness checks pass. Exec19811 then ran
full native desktop/mobile acceptance against the functional405-file source
ledger, after the production build. No source/build/typegen/prototype mutation
or duplicate native runner is allowed during it. Final scans/docs/handoff/commit
and the actual formatted UI increment remain.

## Final native result and changed scope

Exec19811 is terminal:all222 complete Chromium desktop/mobile application cases
pass in738.9s, with zero retries and owned resources cleaned. This is existing
application compatibility acceptance against the new API, not implementation of
the formatted editor/preview/renderer. All test jobs are terminal. Final source/
secret/link/inventory/private/stash evidence is recorded below before commit.

Inspected AGENTS.md and applicable feature/implementation/database/environment
skills; scope/requirements/architecture/contracts/threats and ADR-0029; existing
workflow schemas/models/digest/write/read/router, database head/migrations,
factory/settings, generator, client intents and real fixture/workflow/foundation/
wire tests. Code changes are the additive migration/database head, one format
column/check, closed request/read marker and canonical digest/persistence logic.
The generator follows actual required lists. Existing generators produce the
OpenAPI/types/validators; output is never edited by hand. Tests add format/lifecycle
and typed-boundary evidence, reuse concurrency cases and extend strict wire sample
coverage. No dependency, sensor/forwarder/rule, capture or provider change.

Actual commands include python -m pytest --require-postgres -m "not capacity" -vv
--durations=15 with standard JUnit, the67-case workflow/foundation/schema selection,
python scripts/mg.py api-generate and api-check, pnpm test:client, pnpm format:check,
python scripts/mg.py lint, pnpm build, python -m scripts.app_e2e and python
scripts/doctor.py --services. Pinned runtimes and existing task commands are reused.
The operational migration uses the existing Alembic configuration on the verified
loopback developer connection with exact prior-row comparison, followed by owned
API/worker restart and anonymous contract/readiness probes. No developer note,
preference, credentials, session or audit data is written by those probes.

Contracts/API/privacy/UI dependency, ADR extension, risk register, sprint/backlog/
roadmap, quality, environment and traceability are updated. The existing handoff
helper regenerates CONTENTS.txt at final verification. All prior failures remain
recorded. Fresh capacity, dependency/container vulnerability scan, remote CI,
independent/fresh-machine release and actual formatted UI acceptance are not
claimed. Full retained scope, R-029 and all other release/privacy risks remain.

## Final repository acceptance

The standard whole-source secret scan passes666 files/zero findings in147.05s.
The existing handoff helper regenerates672 inventory paths and validates544 local
document links, eight unchanged runtime/fixture/lock inputs and three reviewed
patch hashes. Accepted source405 hashes, three ignored private-file hashes and
the original user stash match. Final documentation edits receive an additional
changed-content scan before the requested checkpoint commit. All acceptance test
and scan jobs are terminal. Current API/storage acceptance is complete; no whole
MG-097, sprint, retained tier or application goal is declared complete.

Next: actual formatted composition, explicit source/preview review and safe
recorded rendering under the fixed ADR-0039 presentation contract, with real
keyboard/Axe/overflow/XSS/no-media-request and lifecycle/retry evidence. Existing
plain notes stay literal. All retained release/capacity/dependency/independent/
provider/capture and P1/P2 commitments remain; the full application goal is active.
