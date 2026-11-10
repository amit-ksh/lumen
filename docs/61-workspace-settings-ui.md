# Reviewed workspace settings and shared context

Status: implementation preparation while checkpoint60 regression runs; not
accepted UI evidence. Unconnected components, 21 pure client cases and 20
desktop/mobile browser cases are prepared. Initial types caught misuse of the
existing Facts component; corrected types/lint and all 21 client cases pass. The
existing 144 application journeys passed before this unconnected preparation.
The new real-browser journey reproduces absent Settings navigation as a 15-second
locator timeout, one failed desktop case, `artifacts/settings-ui-missing-surface.log`,
driver65955 terminal1. Owned test resources were cleaned. UI preparation remains
uncommitted and outside checkpoint60 source/acceptance; it must be integrated,
visually reviewed and verified as its own checkpoint after the API dependency.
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
