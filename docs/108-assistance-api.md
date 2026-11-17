# Checkpoint108: Authenticated investigation assistance API

Status: local native scope verified across runs; combined108/109 checkpoint verified.
Base9332b9d. This is the backend dependency of MG-074,
not full human-review UI or application acceptance. Side chat owns MG-084 and
uses its own named documents; ADR-0043 is reserved for that work.

## Current qualification after Docker recovery

[Checkpoint110](110-docker-reinstallation-recovery.md) recreates the pinned local
databases and restores the encrypted point-in-time snapshot. The current API
serves actual deterministic assistance without provider access or note writes.

The required native scope executes51 cases:50 pass and one wire inventory
expectation fails,180 versus182 after the new operation. The first fix misses
the second stdout expectation, although JavaScript already accepts182. Both exact
expectations now182; final wire passes16.06s pytest/23.70s driver with complete
69-operation coverage. This is50 initial passes plus one corrected passing wire
run, not one51-case green execution. All15 new assistance cases pass, including
real tenant/auth/role/CSRF, wait-time authority/evidence changes, lock release,
committed budgets and failure paths. No permission or validator is weakened.

Final996 non-PostgreSQL regressions pass151.17s driver, zero skips. Python lint/
format and exact CI typing155 sources pass. The unchanged full scanner covers723
files, zero findings175.88s, before the final109 document/source delta check.
Backend production modules still match the package proof and zero-defect source
review below. The old528-source fence is historical because109 intentionally
changes frontend/tests; use checkpoint109-final-source.json for current inputs.

[Checkpoint109](109-assistance-review-ui.md) implements human review/edit/save.
External AI remains disabled. MG-075/099/107/109, capture and independent/full
release gates remain. The pending host/native statements below preserve the
original chronology and are superseded by this current qualification.

## Scope and inspected contracts

FR-021 and NFR-003/004/005/006 extend checkpoint104/106 and ADR-0040/0042.
Read AGENTS, implementation state, roadmap, requirements/privacy/AI/UI design,
actual evidence/assistance models and assembly, authorization/session/tenant
locking, committed budgets, API boundary/errors, OpenAPI browser classification,
generated client limits, investigation workflow/notes and existing native fixtures.

Deliver POST /api/v1/incidents/{incident_id}/assistance?kind=... for current
analyst/admin only. Accept no request body, actor, tenant, evidence or provider
selection from the client. Reuse current cookie, Origin, CSRF, tenant/object access
and the ordinary bounded evidence preparation. Charge dedicated5/user and50/tenant
per60s using existing committed hashed budgets, not a new limiter.

Return a bounded local envelope containing the freshly authorized EvidenceBundle
and its grounded Analysis, with matching digest and valid local citations. Maximum
512KiB fits the existing1MiB browser response limit. It includes the original
case version for an explicit human note workflow. No incident, alert, baseline,
severity, assignment or note is changed by preparing assistance.

## Transaction and browser authority

A synchronous, non-yielding FastAPI preparation dependency uses the standard
contextmanager adapter around existing authenticated(), applies the existing
analyst role check and prepares immutable values. Its normal transaction exits
before the asynchronous controller starts assistance. Do not manually commit a
dependency, retain an ORM/session across waiting or duplicate credential logic.

After assistance, a new transaction runs that same authentication/role policy,
checks the original tenant/user, prepares current evidence and compares the
canonical facts digest plus local reference mapping. Changed evidence returns
409 without a candidate; revoked/expired/inactive/downgraded/foreign authority
fails under current policy. Commit/close must precede successful HTTP delivery.
Prepared values and the full local map never enter the provider call.

The browser classifier currently recognizes only the yielding authenticated
dependency. Extend its explicit reviewed dependency set with this non-yielding
authenticated preparation. Anonymous/sensor routes remain ineligible; no caller-
supplied flag/name grants browser authority. Generated contracts must expose
cookie/CSRF policy for this actual POST and retain all original classifications.

Production calls assist(minimized_facts) with no provider. Existing Settings still
rejects AI_ENABLED=true; no credential source, model default, SDK, provider field
or egress is added. A synthetic test may pause/replace the assistance callable to
verify waiting behavior; that is not an enablement interface. Before future live
use, MG-075 must also reconcile the browser's10s default request deadline with
the transport's20s maximum, without globally weakening timeouts or security gates.

## Plan and acceptance

1. Freeze clean source/private/stash state. Add HTTP/schema and envelope failure
   tests and observe missing-feature RED before production implementation.
2. Implement the strict envelope, two transaction phases and POST using existing
   auth/budgets/evidence/renderer/threadpool. Catch invalid evidence/output safely;
   cancellation propagates. No provider or domain writes.
3. Verify exact envelope/digest/citations/bytes, no body/untrusted query, browser
   classification, deterministic no-provider result and stale/invalid failure.
4. Native PostgreSQL tests must cover real admin/analyst/denied viewer/foreign,
   anonymous/CSRF/Origin/session/role changes, evidence change, zero domain/audit
   mutations, dedicated budget persistence/recovery and commit failure. During
   a paused synthetic assistance call, a second real transaction must acquire
   the prior authority/head locks and change authority/evidence. No lock timeout
   increase or test-only bypass proves this gate.
5. Generate OpenAPI/client through maintained commands; verify strict client wire
   handling and all old classifications. Run affected static/unit/native and
   broad regression, packaging/security, current service readiness and one
   whole-increment source review before acceptance/commit. Record actual results.
6. Follow with the actual light Hugeicons UI: current-session/record fences,
   loading/error/stale/cancel, cited facts/limits, explicit draft review/edit and
   normal versioned note review/save. Long drafts require explicit editing to
   the existing4,000-character note limit, never silent truncation. Native
   desktop/mobile, keyboard, no-egress/XSS and Axe checks remain required.

No schema migration or dependency version change is expected. Rollback removes
the new unused endpoint/dependency/client operation, preserving existing evidence
integrity, auth and human workflow. No stored state conversion is introduced.

## Host constraint and retained gates

Current C: headroom is about41MB; the user relayed an intention to free at least5GB,
not evidence that it happened. Docker Desktop failed after disk exhaustion. Side
chat owns its approved non-forced prune attempt; primary will not race cache or
engine operations. Continue independent implementation, but native/browser/runtime
acceptance waits for actual safe host capacity and restored qualified services.
All MG-075/099/107/109, provider, capture, independent and retained P1/P2 gates stay.

## Actual implementation evidence so far

The first two tests fail for the actual absent POST and missing envelope,2 failures
in5.39s. Both pass after implementation. Expanded18 orchestration/envelope cases
pass15.50s pytest/17.62s driver. Two earlier body tests omitted Content-Type and
received the existing415 before their expected422: add valid JSON media headers,
retain a separate415 boundary case, and change no production policy. The harness
uses actual HTTP/controller/role/envelope paths but replaces authentication/DB;
it is not real PostgreSQL or independent authority proof.

Full corrected-source996 non-PostgreSQL cases pass147.33s pytest/150.63s driver,
zero failures/errors/skips, warnings as errors;910 native/capacity cases explicitly
deselected. All528 frozen inputs match. All314 typed client cases pass, including
current-CSRF/bodyless dispatch and strict request/response variants. The client
fixture is explicitly schema-only; native wire coverage must validate actual
server values. Whole lint/format, exact CI155-source typing including scripts and
maintained API/client generation/drift pass. The first narrower type invocation
omitted workspace roots; it was corrected without suppressions or source casts.
Current classification has78 API operations and69 eligible browser operations.

One fresh-context read-only whole-increment reviewer is active. No native,
browser, external model, receiver or release result is claimed. Three package
builds and installed acceptance are being collected separately. The test/runtime
host still has only tens of MB available on C. Preserve failure and pending-gate
evidence; the user's plan to free5GB is not actual headroom or Docker recovery.

## Whole-increment review and executor rulings

One fresh-context read-only reviewer finds zero Critical, Important or Minor
source defects. It inspects both transaction phases and supporting real auth/
lock/budget/evidence/renderer/client/native test source, with no runtime execution.
This is independent source review only. No second reviewer cycle or fix pass is
needed for findings; native execution remains mandatory before acceptance/commit.
The executor adopts these rulings, retaining each actual wrong-call cost:

| Considered concern | Executor ruling | Cost if wrong |
|---|---|---|
| Return from inside the authentication context | Preserve normal context-manager exit before delivery, no manual dependency commit. Native commit/lock tests remain. | Unreleased locks or a successful response after failed commit. |
| Human edits and navigation staleness | Keep actor, fresh fact digest and local-map comparisons. Case version/status/time participate in facts. | Stale assistance or citations to changed records. |
| Positive detection locking | Existing positive worker consequences use exclusive tenant-head protection; no new isolation policy. Broader positive-worker/bundle pairing stays MG-099. | Inconsistent selected evidence if assumed concurrency behavior is wrong. |
| Nested native HTTP case mutation | Retain asyncio.to_thread, outside the TestClient portal loop. Actual native execution is still unproven. | A deadlock or false concurrent-human-change qualification. |
| Synthetic client digest | Fixture is explicitly schema-only. Native real-wire coverage must establish actual backend values. | Mistaking shape validation for digest or authority evidence. |
| Browser10s versus provider20s | Current controller supplies no provider. Reconcile deadlines under MG-075 before live use; MG-099 availability remains. | Timeouts or uncertain assistance if enabled prematurely. |

The review identifies native lock-release, authority-change, stale-evidence,
committed-budget and commit/pool qualification as an important unrun gate, not
an observed source defect. Do not reinterpret zero findings as native approval.

## Package and security evidence

All three Python packages build offline: API2.87s, contracts2.47s, runtime2.55s.
The API wheel has126 members and123 source modules, each exact final-source bytes,
clean CRC and no private runtime files. SHA256:
12b4405957874c89d27c40934430ad128739ac51a814c6471e3aed713bc1a400.

A new owned D: venv syncs the unchanged API-only hash-pinned production closure and
installs all three wheels offline. No pytest/jsonschema is present. Python-I with
only the required Windows system path verifies installed workflow identity/bytes,
valid deterministic envelope, mismatched-digest rejection, complete synthetic
mock-provider envelope, actual factory78-operation schema and cookie/CSRF metadata.
The installed route refuses a request without configured authentication/database
with503 and no candidate. This is a packaging/protected-route proof, not real
401/403 tenant authorization, database readiness or live provider conformance.
The proof takes16.72s; complete isolated package verification20.05s. Earlier proof
venvs and private files remain untouched.

The unchanged full scripts/check_secrets.py gate passes718 files/zero findings
in226.92s, including the regenerated validators. All528 tested code inputs and
private3 remain unchanged. No detector/filter/exception or dependency change.
Native collection succeeds:15 cases collected, zero executed. Real PostgreSQL,
real backend-to-JavaScript wire, current native browser/accessibility, production
web build, runtime recovery, independent and full release gates remain unrun.
No checkpoint108 acceptance or commit follows until its required gates pass.

## Ready native gate and latest host observation

After the broad run/review, one test-only extension adds the new POST to the
existing real empty/mixed/NET-003-window/sensor fixture for admin/analyst, with
viewer403 and unchanged bundle/audit checks. Production code is unchanged. Its
lint/format pass. The newer checkpoint108-native-verification-source.json differs
from the528-input broad snapshot only in test_evidence_bundle.py;527 other inputs
match. This change has not executed against PostgreSQL. Combined assistance,
existing bundle and complete browser-wire suite collects51 cases, zero executed.
The native gate must use that newer snapshot and --require-postgres; collection
and source inspection cannot substitute for running it.

Latest read-only host observation: C544,079,872 free bytes, D40,584,851,456; the
Docker Linux engine pipe is absent. This is improved capacity, still below the
user's planned5GB recovery. No restart/pull, force-prune, WSL shutdown, volume
change or new live receiver. The native API cannot be accepted from the earlier
pre-incident developer readiness or installed package-without-database proof.

## Current preservation and continuation

Final candidate inventory724 paths/533 checked local links,8 unchanged protected
configuration/fixture/lock inputs and3 Zeek patch hashes pass. Full718-file scan
remains zero; a later21-file changed-handwritten scan also has zero findings6.01s,
covering the native-test and document delta. All five generated contract files
still match the full scan's frozen bytes. Current528-source native snapshot,
private3 and original stash match; index is empty. Do not stage or commit before
native qualification. No private runtime file or old proof environment changed.

The existing developer API has not been restarted for this increment. Its live
schema/route set must be observed after owned runtime recovery; the installed
78-operation proof above is a separate fresh test process. Do not present this
new endpoint as already served by the old developer process.

Next independent UI work can reuse SessionController's epoch/current-session
fences and IncidentRecord's current-version/writable/stale handling, with the
existing WorkflowDialog for explicit note review/save. Add only a reviewed draft
initial value; preserve the original formatting, normalization,4,000-character
limit, source preview, receipt/unknown-outcome and retry behavior. Preparation
errors are read failures, not claims that a note was saved. The full human UI,
keyboard/mobile/Axe/no-egress and current-source native evidence remain required.
