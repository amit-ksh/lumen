# Reviewed workspace settings and shared context

Status: locally verified UI increment, based on **01bd1f2**, the committed
checkpoint60 API dependency. Initial types caught misuse of the existing Facts
component; corrected types/lint and all 21 new client cases pass. The first real
browser journey reproduced absent Settings navigation as a 15-second locator
timeout, one failed desktop case, `artifacts/settings-ui-missing-surface.log`,
driver65955 terminal1. Owned test resources were cleaned. Navigation/shared
header are now integrated and verified separately from that earlier API commit.
Dependency: checkpoint60 API/ADR-0035. Issues MG-094/057; FR-017/018/019/020,
NFR-003/004/005/006/007/012. Every retained feature and review gate remains.

Use the project UI/feature-plan skills, PRODUCT.md, DESIGN.md, UI spec and active
light Hugeicons reference. Existing configuration dialogs provide explicit review,
consent, focus restoration, one-submit locks and uncertain-write reconciliation.
Use those existing primitives without introducing another mutation framework.

## User outcome

All signed-in roles see the actual tenant-owned label in shared workspace context,
separate from the permanent synthetic-lab marker. Loading/failed/unverified context
never falls back to a fabricated tenant label. Context does not gate unrelated
approved resource navigation. Refresh and session changes clear or replace the
label; failed refresh hides old text. Render untrusted labels as isolated plain
text with wrapping and no HTML interpretation or direction spillover.

Administrator Settings navigation shows current label, inherited/configured
provenance, exact tenant UUID/version and recorded update actor/time where real.
An explicit editor re-reads current settings in a separate review query scope,
shows before/after/tenant/version, then requires consent. Inherited version0 and
unchanged requests remain valid. Maximum version permits no-op but blocks a real
change. No arbitrary key/value or runtime credential/feature editor is exposed.

The read-only readiness panel shows synthetic metadata only, fixture-only source
registration, external AI disabled pending review, DNS/SNI unavailable pending
boundary review, fixed light theme and retention not configured. Explain these
as current application facts rather than permission switches or assurance. Do
not claim settings persistence implements retained provider/retention/source work.

## Data and authority

Validate schema, tenant, nonblank/control-safe labels and provenance before
caching. Shared header reads only minimal workspace/context. Settings full read
requires current administrator. Keys include session epoch/tenant/actor; current
authority and abort/late-response fences remain in the existing session transport.
No read or mutation retries automatically.

Freeze an expected-version intent from the fresh reviewed source. On success,
check exact scope/label/version/origin, real current actor for an actual change,
unchanged provenance for no-op, then read full settings and minimal context again.
All three must agree under the same session epoch/actor/role. Unknown, conflict,
failed readback, wrong tenant/version/actor or concurrent newer change requires
fresh current-state review without another PATCH. Refresh header only with a
validated same-tenant minimal context; no admin provenance enters header cache.

## Acceptance

Pure client tests cover inherited/configured/no-op/max, malformed labels,
immutable intent, wrong tenant/actor/version/readback, no retry and authority
changes. Real desktop/mobile browser tests cover admin edit/readback/reload,
all-role minimal header with no Settings access for viewer/analyst, no-op/stale
versions, actual commit followed by lost response, failed/corrupt reads and
acknowledgements, session/cross-tab late-response clearing, safe strings, keyboard,
focus, Axe and viewport. Review actual screenshots of compact page and dialog,
fix observed defects, then confirm affected journeys. Preserve prior144 journeys.
Run client/types/lint/format/build, API drift, relevant backend regression and
source/dependency scans. Record actual results and commit this UI separately.

Next: all retained native/scenario/capacity/restore/release/P1/P2 work. This
increment enables no external AI, payload/real capture, control, push or deploy.

## Accepted local evidence

All **245 client/application test types pass**, including 21 new closed intent,
provenance, no-op/max, wrong tenant/actor/version/readback, no-retry and session
cases. Focused real browser: **20 passed in 1.1m**,
`artifacts/settings-ui-focused.log`, driver85092 terminal0. Reviewed desktop/
mobile page/dialog images, improved before/after alignment to two columns on
desktop and one on mobile, and replaced internal project wording in the panel.
Keyboard consent/Tab/focus/viewport checks now capture the mobile action area.

Final complete application: **164 passed in 9.2m**, zero retries,
`artifacts/settings-ui-app-accepted.log`, driver19829 terminal0, owned resources
cleaned. All prior 144 journeys retained; 20 new settings cases. Lifecycle/Axe/
viewport and six visually reviewed synthetic captures use the final source in
`artifacts/settings-ui-visuals`. No accessibility exception or rate limit change.
Production build, lint/format, API drift/prototype sync and final 245 client
cases pass. Separate native transport/prototype: **8 passed in 7.7s**,
`artifacts/settings-ui-native-browser.log`. All 13 doctor/service checks pass;
API12244/worker27900/web24700 and schema0018/data/private bundle are preserved.

Source scan covers 515 text files, zero findings, including the separate pending
MG-061 test/plan. Generated checkpoint inventory contains 520 entries, retaining
all prior515. Staged source/inventory/whitespace checks pass; the associated
18-file UI commit excludes the MG-061 Python correction/test.
API/contracts/migrations/locks/fixtures/runtime are unchanged in this UI commit.
Full 1103 backend and both locked dependency audits belong to checkpoint60 and
are not fresh UI reruns. Separate MG-061 uncommitted correction passed132 targeted
cases and is undergoing its own complete regression under
[checkpoint62](62-mutation-authorization-deadlines.md); it is excluded from this
UI commit and the previously loaded API used by this 164-case run.
