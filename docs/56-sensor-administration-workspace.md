# Sensor administration and one-time credential workspace

Status: locally verified implementation, based on 9783dd6. MG-024/025/026/052/094;
FR-002/003/004/017/018/019/020, NFR-002/003/004/005/006/007/012. All retained
roadmap features and agentless/synthetic/metadata-only/human-investigation
boundaries remain. No capture, device control, provider or production enablement.

Inspected AGENTS, clean Git, execution state/roadmap/backlog, requirements/design,
existing sensor schemas/routes/proofs/service and API/constraint tests,
ADR-0014/0018/0011, generated browser client, current UI/session/query lifecycles,
manifests and migration0017. All 13 doctor/service checks pass; existing normal
API28796/worker24244/web6576 are live. Previous goal turn made verified progress:
checkpoint55 committed 9783dd6 with full 960 backend/76 application acceptance.

Outcome: administrators register documented sensors against an immutable capture
segment/mode/interface, rename with current versions, explicitly rotate or revoke
MediGuard credentials with rationale and review. All roles inspect bounded registry
and selected detail, declared scope, contact state/clock reason and explicitly
reported diagnostics. A mode label or heartbeat does not establish capture coverage,
device health or supported live capture. No new backend endpoint/schema is expected.

[ADR-0032](adr/ADR-0032-browser-one-time-sensor-credentials.md) defines ephemeral
one-time delivery: no query cache/storage/URL/log/token retry; require exact owned
registry acknowledgement before display, mask initially, explicit reveal/copy,
discard on close/hide/session transition and explain unrecoverable lost responses.
Rotation invalidates the previous MediGuard credential, not sensor identity or
original evidence. A lost response needs current metadata review and an explicit
new rotation, never automatic replay. Existing API no-op rename/revoke and current
version conflicts remain. Fresh editor reads are isolated from parent queries.

Order: typed immutable intents and exact acknowledgement/scope/authority checks;
light bounded registry/detail and reviewed forms; ephemeral delivery; typed unit
cases; real PG sensor regressions and desktop/mobile registration/rename/rotate/
revoke/authenticated heartbeat/token rejection, conflicts/post-commit loss/
corruption, permissions/session clearing, safe text/focus/Axe/layout. Run final
static/client/build/scans, verify backend/contracts/migrations/fixtures/locks and
prior workflows preserved, update risk/traceability/state, commit accepted scope.

Browser traces/video and credential-bearing screenshots remain off. Any explicit
screenshots show only masked/discarded state. No local normal credential reset or
seed is needed. User/audit/settings, native lifecycle/scenario/capacity/restore,
release/image/payload/provider/production and retained P1/P2 gates remain required.

## Observed implementation and diagnostics

Actual source adds sensor registry/detail, immutable reviewed intents, isolated
fresh editor reads and one-time credential delivery held only by the owning
modal. Typed receipts compare scope, creation/version/name/status and stable
binding against current owned metadata before delivery. Contact may legitimately
advance separately from registry edits. Unchanged names/repeated current revoke
retain server no-op semantics; no token reaches list/detail caches. Explicit
reveal/copy/discard is available, and current session/role changes clear delivery.
The app sends no validation heartbeat. Declared replay/live modes start no capture.

All 161 client cases pass,31 new;62 relevant backend sensor cases pass again in
85.42s on 9 November. No backend, generated contract, migration, fixture or lock
changed. Earlier full 960 backend evidence remains separately recorded in state.

Initial sensor browser run: 18 pass / 6 fail exposed an exact accessible-label
problem: the readonly textarea was nested inside its text label. Explicit
label/id fixes this without weakening value checks. Automatic failure contexts
contained only owned disposable test tokens; the six affected contexts were
sanitized. Teardown now uses the real discard control before automatic snapshots,
with a readonly-value fallback; no user/provider credential was accessed. The
corrected 24-case run was 22 pass / 2 fail because the synthetic heartbeat component
version violated the existing leading-digit format; corrected the fixture and
typed the full input, preserving production validation. Added two declared-mode
cases, bringing the combined suite to 104. The earlier combined run stopped at 38
cases during the session gap, not a passing result. Current real acceptance is
being rerun; final evidence and limitations remain below when complete.

The resumed combined run finished 103 passed / 1 failed in8.7m; all 28 sensor cases
passed. The failure was a retained identity role-switch journey remaining on
`Checking your session`. Its helper now foregrounds and checks tab visibility,
matching the intended user action without changing production auth/retry policy.
This does not prove a product authentication defect or fix. Repeated isolated
role verification and final combined acceptance are required.

An additional user-flow keyboard reproduction failed on both viewport sizes:
discarding a revealed credential removed its focused button without a useful
focus destination. The delivery heading now receives focus when the raw token
is removed. The exact focus assertion is retained for final acceptance. Production
build and current static/audit/secret gates passed before that focus correction;
final affected checks remain required. No generated source was manually edited.

Scope and requirement links: [requirements](02-requirements-and-acceptance.md),
[UI specification](18-ui-design.md), [API surface](19-api-surface.md),
[retained roadmap](28-implementation-roadmap.md),
[threat model](10-security-threat-model.md) and [ADR-0032](adr/ADR-0032-browser-one-time-sensor-credentials.md).
MG-056 audit viewer/verification remains a distinct next increment; current
sensor mutations continue to use their existing transactional server audit.

## Final local acceptance

| Actual command/check | Observed result |
|---|---|
| `python -m scripts.app_e2e` | **104 passed in 6.9m**, zero retries; all prior 76 journeys retained, 28 sensor cases added; owned resources cleaned |
| Repeated identity role transition | **6 passed in 45.3s**, desktop/mobile, three repeats per viewport, no production auth change |
| `pnpm test:client` | **161 passed**, including 31 new sensor intent/receipt cases and application test types |
| Targeted sensor API/constraints/proofs with `--require-postgres` | **62 passed in 85.42s**, including actual PostgreSQL lifecycle/authorization/rollback evidence |
| Existing prototype/native transport | **8 passed in 12.0s**, separate output and runtime environment allowlist |
| Python lint/format/strict types | Pass: 201 files formatted, mypy 118 source files |
| Frontend types/lint/format and production build | Pass; API drift and original prototype synchronization retained |
| Locked Python/pnpm audits | No known vulnerabilities; existing image findings remain a release blocker |
| Source secret scan | **477 text files / zero findings**, final accepted-source scanner terminal0 |
| Source preservation | Git diff confirms backend, migrations, generated contracts, machine fixtures, locks, transport and source producer unchanged; existing protected set 188 files |
| Source inventory | 483 entries, all 476 previous entries retained; no generated API source manually edited |

Final real workflows include reviewed registration/name/no-op/rotation/revoke,
actual isolated machine authentication and old-token rejection, exact duplicate
heartbeat receipt preservation across rotation, declared replay/live registration
with zero contact, scope pagination, read errors, permissions, lost create/name/
rotation/revoke responses, corrupt acknowledgement and competing current version,
explicit recovery rotation, current role/deactivation and cross-tab delivery
clearing, safe text, clipboard success/failure, absent browser storage, keyboard/
Axe/viewport checks. Clipboard tests use a page-local delegate, not the operator's
OS clipboard. The product sends no test heartbeat to validate credential delivery.

The final full run includes the reproduced discard-focus fix. The prior focused
failure was 2/2; the delivery heading now receives focus on token removal. The
role transition helper passed six repeats after explicitly foregrounding its tab;
the full 104 then passed. No production session or rate/retry behavior changed.
The earlier timeout remains in the diagnostic record and does not prove a
production authentication defect or fix. Automatic review quota failures delayed
some operations; rejected commands were not executed or bypassed. The normal
review path subsequently resumed and final verification continued.

Six explicit synthetic desktop/mobile screenshots are preserved in
`artifacts/sensor-ui-accepted-visuals`: review, masked delivery and retained
contact/registry after revocation. Light Hugeicons, readable wrapping, consent,
separated controls and viewport bounds were visually reviewed. No revealed token
was included in an explicit screenshot. Chromium/Axe coverage is finite, not a
claim about every assistive technology or deployed environment.

Changed files: three sensor modules, shared optional dialog copy/consent and
visibility integration; typed client cases and command; actual sensor browser
journeys and precise original inventory assertion; foreground identity helper;
ADR-0032, API/UI/environment/risk/traceability/roadmap/backlog/state and generated
source inventory. Schema0017 and normal data/credentials remain unchanged.
The full backend 960-case result is CP55 evidence, not a fresh full run here.

This checkpoint closes no full sprint, release or application goal. Next IDs:
MG-020/021/052/056/094 user/audit/settings administration; then MG-060-067/093/099
native lifecycle/scenario/capacity/restore/release and every retained P1/P2 issue.
Existing MG-107 image, payload authorization, provider/key and production gates
remain. AI is disabled; no cable/global/OpenAI credential, provider request,
real traffic, payload, clinical action, push or deployment was used. No zero-defect,
clinical safety, compliance or production-readiness claim follows from these tests.

Final production build after the discard-focus correction passed, including API
schema/client drift and the existing prototype generator. The known global pnpm
launcher Node22 notice remains documented; project Node24 selection and all
13 doctor checks pass. The review interruption stopped normal services; actual
process absence was confirmed before restoring only MediGuard's local services.
Last launchers are API30500/worker1248/web24700, with healthy existing database
volumes and unchanged normal credentials. Consult actual liveness before reuse.
The final accepted-source secret scan passed:477 text files, zero findings.
All local gates for this increment are satisfied; the associated commit records
the accepted source. Full application and externally gated release work remain.
