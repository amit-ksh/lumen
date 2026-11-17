# Checkpoint104: Local incident evidence bundle

Status: implementation, one fresh review fix pass and local verification complete;
checkpoint commit is identified in Git history. Base d8d0fd3. No application,
sprint or release completion claim.

## Requirement and implementation scope

MG-070/FR-021 and FR-014 under [ADR-0040](adr/ADR-0040-local-evidence-bundle.md),
[AI safety](13-ai-safety.md), ADR-0005/0008/0025. The
[design](superpowers/specs/2026-11-17-local-evidence-bundle-design.md) and
[implementation plan](superpowers/plans/2026-11-17-local-evidence-bundle.md) preserve
all retained MG-071-075, enterprise and release commitments. Routine inline design
and local implementation are authorized by the user's no-questions/full-goal
instructions; no provider or other product-boundary approval is inferred.

New GET /api/v1/incidents/{incident_id}/evidence-bundle?kind=manual|network|sensor
uses the existing authenticated context/transaction and tenant/head/session/user
locks, selected incident/member/evidence/snapshot reads, dedicated committed
10/user/minute and100/tenant/minute budgets and local PostgreSQL5s transaction
limit. Existing statement3s/auth lock1s limits remain. Query-only actual-body and
duplicate/extra-query checks do not consume the ordinary investigation budget.
All existing readers, including viewer, retain the same object/tenant permissions;
local UUID citation navigation confers no raw-event or mutation privilege.

Explicit typed minimized facts are separate from local_references. No raw address,
UUID, title/summary/notes/rationale/assignee/name/counter/secret enters minimized
facts. Closed source connection states use documented Zeek labels, explicit
unrecognized for other legal labels and null for absence. Preserve separate
severity/evidence/identity confidence, source/receive/snapshot/detection/preparation
times, original revision and source aliases, all original selected witnesses,
server receipt/gap/recovery provenance and truthful sampling. Empty cases valid.

Five alerts,30 matches,105 events,15 windows,5 episodes,161 local references and
262144 actual serialized UTF-8 bytes bound the full local response. Dedicated
ai-evidence-ref-v1 HMAC purpose reuses the existing key, with tenant/case/kind/tag/
resource scope; cross-kind equal alert UUIDs remain distinct. SHA256 covers canonical
minimized facts and excludes preparation time; it is not independent provenance.

No migration, dependency, secret, provider SDK, settings/enablement or deterministic
rule change. AI_ENABLED=true remains rejected. No packet payload, real traffic,
device-side telemetry, control/enforcement or clinical advice. Retained provider,
claim-validator, injection/fallback and human-review UX work is still required.

## Inspected and changed files

Inspected AGENTS, selected requirements/roadmap/backlog/AI/ADRs, package manifests,
actual database services, auth dependencies/proofs/locks/budgets, original worker
and window predicates, baseline revision history, shared investigation models/reads,
HTTP boundary, current API/client generators, package and browser/test harnesses.

Create ai/{schemas,projection,aliases,assembly,service,router,__init__}.py and five
unit files test_evidence_{contract,projection,aliases,assembly,proofs}.py. Modify
only the additional auth proof purpose, factory registration, shared selected reads,
OpenAPI inventory test and actual native/wire tests. Generated OpenAPI and browser
outputs come only from export_openapi.py/generate_client.mjs, now77 total and68
browser operations. Existing local HTML/dashboard assets and dependencies unchanged.

## Actual failures and correction evidence

Installed missing-purpose8 failures0.28s and missing-module collection red0.33s;
actual viewer empty-case route404 instead2003.00s. Complete real window/mixed-case
route red5.75s. Adapted scratch119 tests then pass on installed modules1.03s.

Fresh builder review finds original selected snapshot reason, admission and
exact-five anchor gaps and source-controlled connection-label minimization. Actual
shared-route reason red5.95s and4 admission/count reds15.80s return200 instead503.
A selected matched-event admission red4.73s also returns200. Graph/projection
negative tests fail before correction. Shared selected snapshots now validate the
persisted evaluation reason, original eligible anchor/witness admissions and anchor
membership at exactly5; match reads require eligible original NET-003 admission.
Valid count>5 anchor outside its five witnesses remains. Closed state projection
and graph checks pass138 installed units1.08s. Shared5 cases pass19.59s and further
match/concurrent-order3 pass10.23s. Earlier runs are preserved, not final acceptance.

Initial new endpoint17 native cases pass53.78s; additional5 pass15.74s. The first
concurrency test incorrectly uses status investigating, which the existing contract
rejects422. Correct to actual under_review; no product status change. The test then
observes actual writer blocking via reader backend pg_blocking_pids, rather than
inferring blocking from thread scheduling alone. First static command catches
format/import ordering; maintained ruff formatting/import fixes resolve it.

The complete pre-review native suite60/60 passes229.56s pytest/238.90s driver,
zero failures/errors/skips:24 bundle cases,35 shared read cases and complete real
PostgreSQL/HTTP browser wire180 samples. It covers roles/kinds, empty/mixed cases,
exact witnesses, tenant/current authority, aliases/collisions, strict JSON/chunked
GET body rejection, dedicated user/tenant budgets, seven-real-alert sampling,
actual byte overflow, corrupt admissions, concurrent HTTP status/revocation and
actual backend termination after three2s SQL statements exceed the local5s limit.
The old backend PID is gone, settings do not leak and next pooled request succeeds.

## One whole-change review and fix pass

Fresh checkpoint104_review: no Critical,2 Important,1 Minor. Both Important enter
one TDD pass. Two pure graph time tests fail1.04s;11 native cases fail35.30s with
actual200 vs503 for source interval/bucket and retired/future/expired pinned
revision across selected match, original anchor and witness-only event. Retired
revision interval is made otherwise eligible to isolate the state guard;3 further
cases fail12.75s. Later policy alone remains readable before deliberate corruption.

Shared positive_match now checks inclusive alert interval and the existing detector
bucket() for selected matches/anchors; earlier original witnesses remain outside
that constraint. Bundle graph independently checks selected matched-event time.
Shared positive_fact validates the pinned tenant-owned revision's parent, ACTIVE
state and half-open effective interval with existing request-session cache pattern.
It neither selects current policy nor reruns a rule. Final140 unit cases pass1.76s;
all11 new native cases plus prior genuine current-retirement preservation pass,
12/12 in38.87s. No second reviewer cycle is requested. Full final regression below
is still pending; do not label the earlier60 as post-fix final proof.

Minor deferred: exact positive-worker/bundle concurrency pairing. New native tests
exercise actual human status and revoke writers; existing worker source/tests show
the same conflicting head protocol. Keep MG-099 broader acceptance and never claim
the exact new pairing ran. This is a test gap, not a confirmed functional defect.

Rulings, in order: autonomous local/inline design stands under user instruction
(cost if wrong: reversible local rework, never approval of egress); proposed second
snapshot connection is superseded after inspecting actual exclusive positive
workers (wrong-call cost: mixed evidence or authority ordering); validate actual
reason/admission/exact-five original facts in shared reads (wrong-call cost: invented
positive facts); closed unrecognized source-state category leaves original DTO
available (wrong-call cost: future unknown-label distinction omitted from minimized
facts). Whole-review rulings: existing locks and no extra connection stand;
count>5 outside anchors, multiple historical windows/evaluation and valid shared/
cross-kind navigation stand (wrong-call cost: lost/misattributed evidence);
body/budget/timeout boundaries stand with no global auth/privilege change or whole-
request budget-SQL deadline claim (wrong-call cost: resource/access exposure);
evaluation time may predate later positive promotion and must not imply promotion
chronology (wrong-call cost: false future AI explanation); provider/governance,
image/Zeek/load and independent provenance gates remain separate (wrong-call cost:
unsafe release/egress or tamper-protection claim). Full exact ledger is retained
until accepted commit; all implementation decisions above are reviewable.

## Environment interruption and resumed checks

Automatic approval review could not execute the client/web command because of its
usage limit, reporting4:13AM retry. No action ran and no approval was bypassed.
Ordinary read-only collection/review and a durable allowed-workspace handoff were
used. Clock verification at04:32IST showed the reset passed; the normal approved
execution path resumed. The initial limited-context credential hash denial meant
unverified, not changed. Final backend preflight rechecks private3 hashes and stash
unchanged with approved access, without displaying or using credentials.

Client/static gates now actually pass: generated OpenAPI drift3.06s, browser
contract drift5.11s, all309 clients16.00s driver, web lint104.89s/types15.18s. Final
post-fix Python lint/format and strict149-source types pass, API drift3.80s unchanged.
API sdist/wheel builds offline; exact changed production modules and private-file
exclusion are checked in artifacts/checkpoint104-api-package.json.

## Final local verification

The full root locked offline backend command with --require-postgres and
-m "not capacity" completed:1630 passes,4 capacity deselected, zero failures,
errors or skips,4942.63s pytest/4977.45s driver. All509 frozen inputs and private3
match. Production web build passes27.96s on that source. The outer wrapper's
cp1252 UnicodeEncodeError occurred only while printing its successful log tail;
the actual build exit0 receipt is preserved alongside the reporting failure.

First final analyst browser run has49 passes/one mobile create-case failure,
236.45s, zero retries, owned cleanup and unchanged source/private3. Its modal
retains the draft and shows a60s rate-limit rejection. Original failure context
and workflow read-count artifacts are preserved. The test-local observer reruns
the same full50 cases with unchanged limits, clocks, assertions and mutation
behavior:50 pass,299.89s driver, zero retries, owned cleanup and identical509 source
inputs/private3. No actual budget rejection occurs in this run. The first failure
is not erased or explained by this pass: the exact saturated bucket and triggering
load remain unproven under MG-099. No UI write retry or security-limit relaxation
is introduced. The observer is ignored operational evidence, not installed code.
An earlier diagnostic setup attempt used an unsupported optional screenshot flag;
it exited before browser tests and cleaned its owned resources. Its separate
diagnostic-setup receipt/log are retained and are not counted as executed tests.
Two final desktop/mobile human-investigation screenshots were visually inspected;
the light reference layout and large outline icons remain readable and bounded.

The original named developer volume/schema/private files are not reset or reseeded.
Browser/accessibility, build/package and developer service verification pass.
Final link/inventory, source/staged/private/stash checks and checkpoint commit
follow. Capacity cases were explicitly deselected, not rerun or newly accepted.
All original image MG-109/R-031,
Zeek MG-107/R-029, MG-099 and independent/remote/fresh-machine/off-host/live/provider
release gates remain. Continue MG-071-075 and all retained application work after
accepted checkpoint104. Independent MG-083 remains in the user-owned Sol High chat.


Additional observed gates: fresh dependency audits74 Python packages/536 web
packages, zero findings in both; no lock/dependency change. Existing full-source
secret scanner691 files/zero findings. API wheel120 members, exact10 changed module
bytes, no private runtime files; offline sdist/wheel build passes. Results do not
change PostgreSQL/Zeek image findings or substitute for complete final acceptance.


Rollback of the optional local bundle must retain the shared selected-evidence
integrity fixes. Disable/remove only the new route/consumer/modules as appropriate
and regenerate its public contracts; preserve original admission, reason, time and
pinned-revision guards in existing investigation reads. Reverting the whole change
would restore known evidence-integrity defects. No stored bundle or schema needs
conversion. The unused additional proof purpose is harmless to existing sessions.


Developer API pre-reload inspection found76 operations and no bundle route.
Fresh PID/parent/creation-time/command/listener checks proved the exact owned API
tree before its narrow stop; only the previously verified owned Next tree was
stopped for the build. Database, worker and other services stayed untouched.
Normal pinned mg.py api/web launches restore services in12.05s; all13 doctor checks
pass and actual public schema has77 operations/new route, anonymous bundle401.
Using only the existing synthetic local viewer account, an actual mixed manual
bundle returns200:2 alerts,5 events,1 window,11 local references,13929 bytes, valid
typed contract/digest. Login/logout both200, no investigation mutation or external
AI request. Developer web is http://127.0.0.1:3001. No migration, reset or reseed.


Final preservation/inventory checks verify697 inventory paths,493 local links,
8 protected configuration/fixture/lock inputs,3 original Zeek patch hashes,
all509 tested source inputs, private3 and stash. Exact37-file staged scope and
normalized index-to-worktree comparison pass; no runtime/private file is staged.
The earlier complete691-file secret scan reports0 findings on the tested code.
A redundant full repeat was stopped after fresh process ownership checks while
processing unchanged generated contracts. Its interruption is retained, not called
a pass. Final scanning covers all12 changed Markdown files plus CONTENTS using
the same detector/filter configuration, combined with the exact source fence.
Final staged verification and the actual Git commit identify completion; no push.
