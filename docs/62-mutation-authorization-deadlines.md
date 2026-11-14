# Session availability and authorization deadlines

Status: locally verified checkpoint62, based on **c391f90**.
MG-061/021, FR-017/018/019; NFR-002/004/005/006/007/012. Follow implementation/database-auth skills
and existing ADR-0007/0011/0034. Preserve all features and review gates.

Inspection shows read authorization sets three-second SQL/one-second lock
deadlines after cryptographic locator validation, before tenant/head/session/user
queries. Writes acquire those locks before any domain deadline. A later route
deadline cannot bound that earlier wait. This is an availability hypothesis until
reproduced against actual HTTP and PostgreSQL; do not claim a fixed defect until
corrected evidence and complete affected regression pass.

Actual reproduction: **6 failed in23.17s**, driver7837 terminal1,
`artifacts/mutation-authorization-reproduction.log`. All two-operation/three-row
cases waited past2.25 seconds and returned HTTP200 after the test-owned lock was
released, rather than failing within the existing one-second policy. Owned test
transactions/requests cleaned up normally. A minimal uncommitted correction
moves the same policy before both read/write authorization locks, preserving
cryptographic locator rejection before SQL. Corrected target: **132 passed in
258.49s**, driver37471 terminal0, `artifacts/mutation-authorization-targeted.log`;
six contention cases and all selected auth/audit/settings regressions. Ruff
lint/format217 files and strict mypy126 sources pass. Complete backend:
**1109 passed in1872.25s (31m12s)**, no skips, driver81084 terminal0,
`artifacts/mutation-authorization-full-backend.log`.
This test/correction is outside the Settings UI checkpoint and its frozen
previously loaded application API; each has separate acceptance evidence.

Reproduce an administrator submitting a settings change or rotating a session
while another owned transaction holds the tenant audit head, browser session or
user row. Observe HTTP/elapsed time and transaction consequences. Never leave a
lock/test request running; release the test-owned transaction before joining it.

If reproduced, apply the existing deadline policy to protected mutation
authorization after locator proof validation and before the first SQL statement.
Keep invalid locators SQL-free, lock order and current-role/version/session checks
unchanged. A timeout must roll back and return safe unavailable without an audit
or domain change. Existing exact retry/unknown-response handling remains.

Gate: real six-case contention reproduction and corrected HTTP acceptance;
complete auth/audit/domain concurrency and backend PostgreSQL regression, all
operation wire validation, static/client/build/secret/dependency checks and
existing application journeys. No schema, feature or boundary change is planned.
Restart only the owned API after acceptance; worker logic remains unchanged.
Record actual evidence and commit separately from the Settings UI checkpoint.

## Visible session lifecycle findings and correction

The first fresh full application run passed163/failed1 in9.3m. A mobile mapping
deactivation case failed before credentials: the actual page stayed Checking
your session. Its mutation and clearing assertions were not changed. A bounded
probe opened20 anonymous tabs per viewport successfully. Headless Chromium does
not hide background targets; its initial hidden-state fixture assumption failed
two cases and was corrected to explicitly modeled platform visibility signals.
That four-case suite passed in35.1s. No production assertion was bypassed.

A visible suspended in-flight restore without a later resume event reproduced
the same stuck state on both viewports, with exactly one auth read and a
visible/focused document (`artifacts/session-resume-reproduction.log`). This is
a confirmed path to that state; the exact original platform-event ordering was
not captured. A provider subscriber now schedules coalesced read-only
verification whenever visible cleared state can safely resume. It reaches
ready/anonymous/unavailable, without retrying login/logout or domain writes.

An additional real-browser cross-tab probe caught a queued read escaping a
pending remote transition: two failures, two auth reads instead of one
(`artifacts/session-remote-reproduction.log`). A dynamic foreground/remote
condition is now checked before and after awaiting pending authentication.
Hidden/unmounted/remote-busy contexts stay blocked. The new client regression
preserves this barrier; all **246 client cases** pass. Corrected lifecycle:
**8 passed in39.0s**, driver56641 terminal0, all owned resources cleaned.

The next complete application run passed171/failed1 in9.6m. Its original mobile
journey and lifecycle guards passed; an intercepted negative audit response hit
Playwright's CDP body-cache error on an unused JSON reread. The actual page stayed
on Audit. Negative tests now wait for HTTP200 and the unchanged corruption/schema,
one-request and UI rejection assertions; only value-bearing checks reread JSON.
No timeout, retry, production limit or business assertion was weakened.
Corrected complete audit module: **20 passed in59.5s**, driver4600 terminal0.
Final complete application regression: **172 passed in9.4m**, zero retries,
`artifacts/session-availability-app-confirmed.log`, with owned resources cleaned.
The earlier process handle was already closed on continuation; the terminal log
records success. Complete backend collection confirms679 PostgreSQL/430 other
cases. Final13 service/environment checks pass; final formatting and secret scan
pass (517 text files, zero findings). Dependency audits from checkpoint60 remain
the applicable unchanged-lockfile evidence; they were not repeated here.

Production build/drift/prototype sync and lint/format/types pass. Native API
launcher7656 replaces12244; worker27900/web24700 and schema0018 are preserved.
Actual native held-head protected write returns safe HTTP503 in1.020s; the same
session remains valid and settings/audit are unchanged. Logs/report are
`artifacts/mutation-authorization-native.log` and its proof JSON. No migration,
seed reset, credential/fixture/rule/lockfile change, provider egress or deployment.

Inspected shared authorization, all session refresh/suspend callers, provider,
client and real browser/HTTP tests, manifests, migrations, running services and
the affected ADRs. No other caller needs modification. This checkpoint completes
the reproduced MG-061/021 defect paths, not the full hardening sprint. Next ready:
record the completed local MG-067 rehearsal, then MG-031/093/099 measured repeated
synthetic workload and retained release/P1/P2 acceptance. Zero-error assurance,
production readiness, independent security review and externally gated work are
not inferred from these local tests.


## Checkpoint95 regression-harness synchronization

[Checkpoint95](95-selected-metadata-csv-api.md) exposed a test scheduling race
under the full functional workload. The original test could release its holder
on a submission-time timeout before a delayed request attempted the row. A
pinned three-second startup delay reproduced that HTTP200 failure. The corrected
test starts the unchanged <2s assertion at the actual contended SQL attempt,
retaining expected HTTP503, unchanged settings/audit and valid chain checks.
All six cases pass normally and with the delay. Disabling the real one-second
SQL lock deadline on the isolated test connection still makes the corrected
test fail with HTTP200. Production authorization/deadline code and the original
native evidence remain unchanged. This distinguishes scheduler startup from SQL
lock wait; it does not promise a universal two-second request latency under load.

## Checkpoint96 pending-session recovery

The complete CSV application regression exposed an existing new-tab Checking
your session failure after 28 passing cases. Original platform event ordering
was not captured; the exact focused case and the same 29 preceding workflows
subsequently pass. A repeated debug setup correctly reaches its unchanged login
budget, which is retained. No original baseline assertion or timeout is changed.

A deterministic native browser case proves a concrete additional path: access
starts hidden, then becomes visible without a resume notification and remains
stuck before a check. The new case fails against the original provider. One
checking-only timer now invokes the existing guarded/coalesced read-only restore,
and stops on ready/anonymous/unavailable/unmount. It cannot authorize hidden or
remote-transition access, retry login/logout/domain writes, or extend server
session authority. All 12 lifecycle cases pass in 43.0s, including a controlled
5s clock advance proving no automatic retry after terminal failure. Full final
acceptance is recorded in [checkpoint96](96-selected-metadata-csv-ui.md) and state.
This fixes the reproduced path without claiming the original event order.
