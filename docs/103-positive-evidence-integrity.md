# Positive investigative evidence integrity

Status: locally verified checkpoint103. Final acceptance below supersedes the
historical in-progress labels. MG-110/P0, R-032; ADR-0009 and ADR-0025.
Base c84f830. Retain all product/feature commitments and current runtime pins.

## Problem and expected behavior

Four real authenticated PostgreSQL/HTTP owned-schema corruption cases return200
for a wrong original NET-003 witness port or inactive original witness/anchor/
positive-match policy. The deterministic detector itself correctly requires the
original port and active policy. These are investigative read-validation gaps;
ordinary fixture admission is not claimed to create those corrupt rows.

Selected positive facts must satisfy their captured active policy and approved
DTO, and each original witness must match its original anchor responder port.
Contradictory or unrepresentable selected facts return the existing safe503
evidence_unavailable response without disclosing input values. A later current
policy retirement must not invalidate captured active historical evidence.

## Implementation and scope

Add one shared positive_fact helper in investigations/service.py, reused by
network match, original anchor and original witnesses. Check the missing port
comparison alongside existing source/device/peer/TCP/state/time guards. Reuse
all existing tenant/auth/current-session/rate/timeout/catalog/graph checks.
Active-baseline database constraints already require non-null parent/revision
references; do not add redundant storage, a policy lookup or a schema migration.
No API/schema/browser generation change, dependency, detection predicate change,
new provider, key use or retained-feature reduction is needed.

## Verification and execution ruling

Repeat the four regressions as tracked tests on the installed source before the
fix; add a meaningful invalid identity projection case and unchanged historical
readback after later policy retirement. Verify the native read, original-window,
historical-event and human-workflow files, static checks, unchanged contracts and
affected real analyst browser journeys. The complete1437-case backend and252-case
browser baseline just passed under checkpoint102; rerun relevant changed behavior
rather than unrelated recovery/capacity code. No threshold/assertion is weakened.
One fresh independent whole-increment review follows verification, as required by
the executing-plans skill. Record and address important findings in one fix pass.
Commit only after actual final checks, preserving private files/stash and live
services. This does not close image/runtime, broader load or release gates.

## Next feature

MG-070 local evidence-bundle scratch remains at checkpoint103-candidate for
historical artifact identity; it is not activated by this correction. Its eventual
tracked feature increment follows this checkpoint (checkpoint104), with its own
ADR0040/authorization/tenant/atomic-read/deadline/wire acceptance. Provider egress
and real-key use remain disabled; every retained feature remains required.

## Initial installed-source reproduction

Six actual tracked cases execute: four fail/two pass28.03s pytest/33.26s driver.
The three policy contradictions still return200; invalid selected identity does
not return the required safe evidence503. The historical-retirement case passes.
The initial port case also passes because its chosen witness can be another
snapshot's anchor and the old anchor guard then rejects it. This is not proof of
witness-port correctness. Select an original witness outside ALL selected anchor
IDs to isolate the missing guard; retain the initial result and repeat before
changing production source. No assertion or product predicate is weakened.

Corrected installed-source reproduction: five failures/one historical success,
28.70s pytest/33.43s driver, clean execution/no skips. The port witness excludes
all selected anchors. All five cases now isolate the intended failure before the
production file changes. The exact candidate3ad3319a... is then installed; green
results are pending. Actual long-lived API still needs its owned restart after
verification. The candidate adds only the shared guard and missing port check.

## Installed-source acceptance so far

All23 native read cases pass110.06s driver, clean JUnit. All103 affected original-
window/event-snapshot/human-workflow/application-scenario/wire cases pass364.18s
pytest/377.70s driver, clean JUnit and no skips. Full Python lint/format/mypy and
unchanged public/browser contracts plus all309 client cases pass. All496 frozen
candidate input hashes match. Native analyst browser and owned API restart remain.

Ruling: the skill review-package helper requires a nonempty committed range, but
the requested checkpoint commit follows completed verification. Do not create a
fake or premature checkpoint to satisfy that helper. Use an explicit read-only
working-tree review package of the exact base diff plus BOTH new spec/plan files,
with all496 hashes fenced. Cost if incomplete: a reviewer could miss an untracked
file; include the complete current Git path list and actual untracked contents.
One fresh reviewer judges the entire increment; no repeated reviewer cycle.

## Single fresh review and one fix pass

Fresh checkpoint103_review finds no critical issues, two important gaps and one
minor. Important1: selected NET-003 match reads can still show successful SF (or
a non-TCP tuple) as failure evidence. Important2: a matched evaluation can show
another rule's allowed reason. Existing snapshot anchors reject SF; the match
route must agree, using its already loaded event/rule/reason only. Add six owned-
schema native cases covering both SF routes, all three rule/reason bindings and
a DB-valid non-TCP NET-003 tuple before the one implementation fix pass.

The first candidate's50 analyst desktop/mobile cases pass358.78s driver, zero
retries/owned cleanup/source fences. This is baseline evidence, not acceptance of
the pending review corrections. Final changed-source gates must be rerun.

Final: minor (deferred): strengthen the existing five corruption assertions to
require an exact public envelope for each identity value. The current safe error
uses the shared fixed ApiError message, and new important-finding tests explicitly
pin its public envelope; the original per-case assertion breadth is not expanded
as a separate polish change in this fix pass.

Final: Ruling: native browser/live API readiness was declined during static review
- complete actual final-source browser and owned restart before commit - otherwise
an unverified user-facing regression could be missed.
Final: Ruling: whole-root/load/image/release acceptance exceeds this local read
increment - run the affected complete files and retain every independent runtime/
load/image/release gate - this cannot support a full-system acceptance claim.
Final: Ruling: recomputation/temporal admission/current policy/provider behavior is
unchanged - validate contradictions from already selected stored fields only,
retain original detector tests and disabled egress - arbitrary privileged DB
rewrites are not proven correct by a selected-fact projection.

The six new real PostgreSQL/HTTP cases execute before the fix: five fail/one old
safe snapshot path passes21.79s pytest/27.27s driver, no skips/setup errors. This
confirms selected SF, non-TCP NET-003 and each of the three wrong-reason pairs.
The single review fix pass now extends positive_fact with the original NET-003
TCP/S0/REJ requirement, and validates matched reason against the loaded original
rule/version with one small helper. Every caller uses its already verified rule;
no query, schema, detector, cache, API shape or dependency changes. Final132-case
native and50-case browser acceptance is pending on this exact new source.

## Test-environment interruption during final verification

The first final suite reports setup errors because the exact test service is
stopped before the run. Observed FinishedAt17:56:35UTC, exit0, OOMKilled=false;
who or why is not established. The developer18.7 container/volume remains healthy.
Stop only the current pytest child tree after PID/creation-time/command checks;
keep the partial log and missing-JUnit result as unaccepted dependency failure.
The first controller timestamp conversion fails before touching any process;
correct typed DateTimeOffset conversion then verifies and stops only that tree.

Restart the same test container only after checking exact project/service/image,
loopback55432, tmpfs/no persistent mounts and repository-local credential binding.
Actual180007, TCP and role/database query pass2.47s. Source dev container/volume,
private3 files and all496 final source hashes remain. Rerun complete132 after a
real database preflight, using fail-fast for errors while retaining every passing
case requirement. Final static/contract/309-client checks already pass and do not
need another run because production source is unchanged. API/web are currently
absent and need confirmed-own restoration before readiness acceptance.

The restored/preflighted final suite now passes ALL132 cases447.55s pytest/
465.00s driver, clean JUnit/no skips and all496 exact final source hashes matching.
This includes29 complete read cases plus103 original-window/event-snapshot/human-
workflow/scenario/real-wire cases, covering both important review findings after
their native reds. Final static/unchanged-contract/309-client checks also pass.
Final50 analyst browser and actual configured service restoration remain pending.

## Final browser result still prevents acceptance

Final source50 analyst desktop/mobile:48 pass/two fail343.13s driver, zero retries,
owned cleanup/source496 unchanged. Desktop formatted admin/network notes time out
in openSignIn after logout; mobile note response-loss setup hits CDP response-body
disposal in createCase after navigation. Preserve full logs and contexts. The
existing captureJson helper already reads bodies before delivery and should be
reused for the known test harness race. Login-transition/root transport behavior
needs actual diagnosis, not weakened timeouts or a claim that teardown aborts are
the cause. Final native132/static309 remain accepted on unchanged backend source;
full final user-facing acceptance and restored services/commit are pending.

## Final local acceptance,17 November2026

Both important review findings are fixed in the single pass after actual native
reds. Final132 cases pass447.55s pytest/465.00s driver, clean JUnit/no skips:
29 complete selected-read cases and103 original-window/event-snapshot/human-
workflow/scenario/real JavaScript wire cases. Full Python lint/format/strict typing,
unchanged76/67 contracts and309 clients pass. No query, schema, detector rule,
public API, package dependency or provider configuration changes.

The shared createCase browser helper now reuses existing captureJson to read the
actual response before delivery/navigation; all original receipt, human version,
UI and retry assertions remain. No mutation retry is added. This corrects the
observed CDP response-body-disposal error. The two previously failing journeys
then pass12 independent desktop/mobile executions97.28s driver, zero automatic
retries. Temporary public pre-timeout diagnostics observe no pending case and are
restored byte-for-byte afterward. The login delay does not reproduce; its root
cause is NOT established and remains MG-099, not mislabelled fixed by captureJson.

The complete final50 analyst desktop/mobile cases then pass289.78s driver, zero
retries and owned cleanup, on a fresh explicit confirmation source ledger.
Only the browser helper differs from the132-case source; all production and
other495 source inputs match. Preserve the prior48/two-failure run and contexts,
not as acceptance. No timeout/assertion is weakened or failed receipt overwritten.

The API sdist/wheel build offline4.26s with the pinned backend. All113 wheel
members exclude private runtime files; the changed service bytes match exactly.
Restore only the actually absent API/worker/web processes using the already
verified one-off helper:11.50s, all13 doctor checks, complete successful worker
sweep and liveness afterward. Actual PostgreSQL180007, original container/volume,
cluster role digest/database OID, schema0020,52 tables/520 pre-start rows, audit
and model drift checks pass. Private3 files and original stash remain unchanged.
Configured local origin is http://127.0.0.1:3001, external AI disabled. Reused
helper logs have checkpoint102-restored prefixes with unique token7dcaedeb3de9-
428e963cfc0c46ec3b50; receipt checkpoint103-services-restored.json identifies them.
No reset/reseed/migration, service kill, provider use or capture is performed.

Actual evidence: checkpoint103-final-regression.*, final-static.*, focused-browser.*,
harness-verification.json, confirmation-{source,browser}.*, api-package.json and
services-restored.json under ignored artifacts. Final index/link/source/private/
stash/secret checks gate the local commit. The minor assertion-breadth suggestion
and every declined-to-judge ruling remain recorded above. MG-099 resource/login/
load causes, PostgreSQL/Zeek image findings and independent/remote/fresh-machine/
off-host/live/provider release gates remain. No whole sprint, release or app goal
closes. Continue complete MG-070 after this checkpoint; independent MG-083 belongs
to the user-created Sol High chat, with its own checkout/approval requirements.
