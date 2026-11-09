# User administration workspace

Status: locally verified, based on 6e62f49. MG-020/021/057/094;
FR-017/018/019/020 and NFR-002/003/004/005/006/007/012. All project scope,
agentless synthetic metadata and human-investigation boundaries remain.

Inspected clean Git, AGENTS, execution state/roadmap/backlog, current manifests,
migration0017, user/session schemas, routes/service, browser transport and
role/version/CSRF tests. All 13 doctor checks pass; owned normal launchers
API30500/worker1248/web24700 are live. Previous turn made verified progress:
checkpoint56 committed 6e62f49 with104 real application journeys.

Discovery: user APIs exist, but there is no audit HTTP router or editable
workspace-settings API. Earlier API prose overstated settings availability.
Implement this ready user UI increment first; audit list/verification and a
persistent closed settings contract remain required dependencies, not a removed
commitment or an interface backed by invented data.

Outcome: administrators read bounded user pages/details, create accounts with
explicit role and an ephemeral initial password, review current role/active
changes and revoke existing sessions. Current session authority and tenant scope
are server-enforced; last-active-admin protection is retained. No delete,
password reset or account recovery endpoint is invented. Unchanged access may
retain the current version. Changes/revocation affecting the current actor must
immediately revalidate and hide the old workspace, without a stale readback.

[ADR-0033](adr/ADR-0033-user-administration-review-and-self-access.md) defines
frozen one-submit requests, exact owned acknowledgements, no automatic retries,
ephemeral password handling and self-access revalidation. Current session revoke
returns an operation acknowledgement, not a per-session receipt/count; describe
that limited result accurately. New sign-ins remain allowed for active users.

Plan: typed intents/validation/authority and acknowledgement checks; accessible
light Hugeicons user list/detail and reviewed forms; real desktop/mobile create/
login/access/revoke/self/last-admin/failure/role/tenant/session/safe-text/focus
acceptance; existing PostgreSQL authorization and transactional regressions;
static/build/security gates and exact protected-source preservation. Update
API/UI/risks/traceability/backlog/roadmap/state and commit the accepted increment.

No backend/migration/dependency change is expected. Passwords stay in the owning
editor's ephemeral state; never query caches, browser storage, URLs, logs or
screenshots. Clear password fields before automatic failure diagnostics. Provider
AI stays off; no other-repository or global credential is read. All audit/settings,
native/scenario/capacity/restore/release and retained P1/P2 gates remain required.

## Current evidence and diagnostics

All185 typed client cases pass (24 new), and frontend types/lint/format pass.
Existing auth API/boundary regression passes43 cases in56.40s, including real
PostgreSQL role/tenant/CSRF/last-admin/session and failure evidence. Initial
contract tests caught an overly wide create-intent return type and a maximum-
version restriction that incorrectly blocked versionless session revocation;
the focused test now passes and the UI retains that operation. Two apostrophe
lint errors were fixed without suppressing rules. No backend/schema change.

Initial focused browser result:19 passed/1 failed in1.3m, at sign-in. Added a
safe HTTP-status assertion; diagnostic result18 passed/2 failed in1.0m confirms
429 from the existing30/direct-peer/minute ceiling after deliberate login/
re-login security checks across both projects. Limits, counters and retries
remain unchanged. Standalone verification can run each viewport in a separately
owned lab; full combined acceptance is being run against all124 retained/new
cases. Failed runs remain recorded, never counted as passing evidence.

Final full real application acceptance: **124 passed in 6.7m**, zero retries,
driver97945 terminal0, `artifacts/user-ui-app-expanded.log`; owned resources
cleaned. All prior 104 cases remain and 20 user cases are added. Actual login,
old-session rejection, role changes, deactivation/reactivation, unchanged
versions, limited revoke acknowledgement, self-authority clearing, response
loss/conflicts/corrupt replies, role denials, failed reads, cross-tab clearing,
safe text, keyboard/Axe and both viewports pass. Last-admin protection is
verified by existing real PostgreSQL tests, not claimed as a browser case.
Four reviewed synthetic images are in `artifacts/user-ui-accepted-visuals`;
password inputs and values are absent from explicit screenshots.

Production build, API drift/prototype sync, formatting, lint and application/
client types pass. Python lint/format covers 201 files and strict mypy covers
118 sources. Both locked dependency audits report no known vulnerabilities.
API stays 64 operations / 55 browser operations; migration0017 unchanged.
No detection/backend/contract/fixture/lock/transport/test-producer source was
changed, so checkpoint 55's full 960 backend result is not a fresh result here.
All audit/settings/native/scenario/capacity/restore/release/P1/P2 gates remain.

Final source secret scan: **484 text files / zero findings**,
`artifacts/user-ui-secrets-final.log`. The generated source inventory has 490
entries and retains all 483 prior entries. Direct Git diff shows no changes
under backend/forwarder/contracts/browser transport or to locks/application lab
producers. All 13 pinned doctor/service checks pass in
`artifacts/user-ui-doctor-pinned.log`; normal API/worker/web and database volumes
were preserved. The global pnpm launcher notice does not change the project
runtime: `pnpm exec node --version` reports v24.22.2.

Independent native browser transport regression: **4 passed in 2.6s**,
`artifacts/user-ui-browser-transport.log`, desktop/mobile strict CSP, actual
cookie/Origin/CSRF/compression and malformed-response rejection. This targeted
run does not claim the separately retained prototype cases were rerun.

Independent native browser transport regression: **4 passed in 2.6s**,
`artifacts/user-ui-browser-transport.log`, desktop/mobile strict CSP, actual
cookie/Origin/CSRF/compression and malformed-response rejection. This targeted
run does not claim the separately retained prototype cases were rerun.

Final source secret scan: **484 text files / zero findings**,
`artifacts/user-ui-secrets-final.log`. The generated source inventory has 490
entries and retains all 483 prior entries. Direct Git diff shows no changes
under backend/forwarder/contracts/browser transport or to locks/application lab
producers. All 13 pinned doctor/service checks pass in
`artifacts/user-ui-doctor-pinned.log`; normal API/worker/web and database volumes
were preserved. The global pnpm launcher notice does not change the project
runtime: `pnpm exec node --version` reports v24.22.2.
