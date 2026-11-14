# Checkpoint98: Private saved-filter browser workflow

Status: locally implemented and verified; all222 distinct native cases pass
across the source-bound runs described below, with retained failed attempts. Scope: MG-097, FR-015/018/019 and
NFR-002/005/006/007/012 under [ADR-0038](adr/ADR-0038-private-saved-filters.md).
The accepted [server increment](97-private-saved-filter-api.md) is unchanged.
Saved-filter UI acceptance alone does not complete MG-097: richer safe notes and
all retained [roadmap commitments](28-implementation-roadmap.md) remain.

## User behavior

Network events, Alerts and Incidents now include a light private-filter panel
with a36px Hugeicon, labelled native choices and44px controls. Save as new stores
only the currently applied typed predicates. Draft filter fields, pagination,
cursors and results are excluded. Names use1..64 NFC-normalized Unicode scalars,
without controls/line separators; the form permits64 supplementary characters.
Names remain case-sensitive and private to the current user/resource.

Apply reads and checks the exact selected owned version before updating the real
filter controls and returning to the first result page. Dates stay fixed rather
than moving with the clock. Replace explicitly uses the reviewed preference,
current name and applied predicates. Delete requires a separate confirmation,
with a keep/cancel path. Current viewer alert/incident access remains; event
preferences still require analyst/admin. Existing data visibility caveats stay.

Every successful mutation must match the current tenant/user/resource, exact
name/predicates, version and provenance; a fresh complete bounded private list
must independently contain the acknowledgement, or confirm deletion's absence.
Semantic predicate comparison preserves port zero, UUID/address normalization,
offset timestamps and all six fractional digits. Missing and null optional
predicates are equivalent; arbitrary unknown fields are rejected.

Lost, mismatched or conflicting replies block further saved-filter writes until
an explicit successful fresh list review. The outcome barrier belongs to the
stable resource/session panel, while applied-filter changes reset only editor
selection/drafts. A failed refresh cannot clear it. Immediate duplicate activation
sends one mutation. Layout cleanup aborts requests when leaving the editor;
post-await session checks reject late navigation/sign-out replies. No automatic
production mutation retry, provider egress or browser credential/content storage.

Save/apply/delete/refresh announcements retain keyboard focus when the editor is
replaced. Native keyboard, safe untrusted names, light desktop/mobile layout,
Axe and viewport bounds are exercised. The original Mediq reference is preserved;
the active HTML adds a clearly disabled preview using an existing materialized
Hugeicon. It does not pretend to read or write live preferences.

## Observed corrections and evidence

Initial native acceptance was red because the panel did not exist. The first
implementation's create receipt required identical created/updated timestamps;
real API clocks are read separately. The focused reproduction was red, then the
client accepted ordered clocks while preserving exact scope/version/predicate
and readback checks. No backend contract was weakened. A populated native select
needed its actual combobox role in the test; DOM and accessible names were
inspected before correcting that lookup.

All305 client cases pass on the initial completed intent boundary. All22 focused
desktop/mobile cases pass, including real predicates/reload, all three resources,
viewer CRUD, wrong owner/list/acknowledgement, stale selections, uncertain outcomes,
keyboard/Axe/overflow and late replies. Four additional immediate-double-activation
and navigation/sign-out checks pass. Six screenshot artifacts are retained and a
desktop/mobile pair was visually inspected.

A further real browser regression proved that changing applied filters could
clear the editor-local uncertainty flag. It was red before moving outcome state
to the stable panel. The exact desktop/mobile path and then all22 cases pass,
including blocked controls after a failed fresh read. Keyboard focus also was
red when saving replaced the editor; focus now moves to the persistent result
announcement. All22 focused cases pass again after that correction.

The first complete222-case run records152 passes/70 failures in531.64s. Its first
failure was HTTP429 from shared test-account provisioning; repeated worker
restarts then hit the setup account login budget. Failures remain archived.
Setup now waits once only after an explicit typed rate_limited429 and valid
Retry-After of1..60 seconds. Other errors/unknown outcomes are never repeated.
The setup login fixture alone permits that wait; lazy account provisioning adds
only the actual requested wait to the case wall budget. Product response/action
assertions, production limits and Playwright test retries remain unchanged.
A real PostgreSQL case proves the31st creation is rejected before storing a user,
then one explicit request after the window creates exactly one additional user.
That case and unchanged cross-instance/concurrent login-policy cases all pass.

Another verification attempt mistakenly ran next build concurrently with native
browsers. Installed Next build code recursively cleans .next; configured test
output is .next/e2e, so that overlap invalidates acceptance. That run finished
219 passes/three failures in1133.2s with owned resources cleaned. Two early
session/navigation failures occurred during the overlap. The third, an existing
user lifecycle test, lost CDP response-body access after frame disposal; its
original disposal trigger was not captured. The scoped test observer now reads
the actual upstream acknowledgement before forwarding it to the browser, with
zero fetch retries or redirects. Existing status/body/UI assertions remain.
Non-mutation routes fall through to existing handlers. Repeated native user
lifecycle/self-access/self-revocation checks pass12/12 after making the new test
username unique per invocation. The earlier repeat's two409 conflicts remain
recorded; no production uniqueness guard or unknown-outcome retry was changed.

The clean sequential production build passes in116.24s. Static/type and all305
client checks pass. Final formatting of the reference and user observer passes
the full format check. Desktop/mobile prototype preview passes with zero Axe
violations or overflow and visually inspected screenshots. Its initial one-off
Axe driver incorrectly used a bare browser page; an explicit browser context
corrected that driver without changing the app. Actual failed logs are retained.

The next full sequential run completed220 passes/two failures in1055.38s with
owned resources cleaned, against402 unchanged source hashes and no overlapping
build. Both failures were audit CDP body observers (navigate and verification
run), not assertion failures about audit values. The existing fixture now shares
captureJson across those happy paths and user approvals, reading the real
upstream reply before browser delivery with zero retries/redirects. The audit
requestCheck helper remains unchanged for injected corrupt/unavailable replies;
those fault handlers must still execute, with original attempt/count/UI checks.

Review found an actual name-contract mismatch: JavaScript trim removes U+FEFF,
while the existing Python strip contract preserves that permitted character.
The client regression failed with the wrong normalized name. The first native
assertion ran before confirmation and therefore demonstrated a test race; it
was corrected to wait for confirmed save. The proper settled desktop/mobile
reproduction then showed the saved option missing U+FEFF. Trimming only remaining
allowed Zs boundary spaces now matches Python; Cc/Zl/Zp rejection is preserved.
The one-off red run restores the exact corrected source in finally, with a
recorded SHA256. No server contract/data/migration change is needed.

All305 final client cases, full format, static/type checks and final production
build32.54s pass. The earlier clean build116.24s is also retained. The whole-source
scan passes662 files/zero findings in474.84s, before the final observer/Unicode/docs
edits; a final changed-path scan remains required. Final broad native exec87297
completed221 passes/one failure in1316.94s with owned resources cleaned. All22
saved-filter cases, both audit files and all user cases passed on final production
code. The remaining failure was another CDP response observer in existing mobile
capture creation. Capture/mapping approval observers now reuse the shared helper;
all original UI/status/fault assertions remain, with a unique synthetic slug for
repeatability. Only identity.spec.ts differs from the402-file broad source ledger.

Two static-only attempts caught incorrect mapping-create/revision typing in the
new observer; neither started browsers. Distinct response overloads and their
formatted implementation pass305 client cases and full formatting. Final
exec86692 is terminal: all28 complete identity cases pass in156.02s, followed by
four repeated desktop/mobile capture/mapping lifecycle cases in73.57s. Owned
resources are cleaned in both runs. Exact case/source reconciliation accepts all
222 distinct native cases:194 unchanged broad passes plus28 corrected identity
passes. Only identity.spec.ts differs from the broad402-file source ledger;
all application code and other test files remain identical. No uninterrupted
all-green broad run is claimed. Final source and case proofs are native-coverage
and final-test-source receipts. All failure logs remain.

The changed-source scan passes29 files/zero findings after the whole-source662/
zero scan. All13 final readiness checks pass. The existing handoff helper
regenerates668 inventory paths and validates498 links, eight unchanged protected
runtime/fixture/lock inputs and three patch hashes. All402 accepted source hashes,
three private files and the original user stash are preserved. Final documentation
edits receive an additional changed-content scan before commit. No fresh capacity/
dependency/remote-CI/fresh-machine/independent-release claim.

## Changed scope and verification commands

Inspected AGENTS.md, the retained roadmap/backlog, ADR-0038, saved-filter schemas
and routes, typed event/investigation consumers, SessionController and existing
client/native/auth-rate tests. The implementation plan was private intent/readback
validation, shared light controls in all three consumers, persistence/failure/
authority/keyboard acceptance, then final scans/docs and checkpoint commit.

Production changes are saved-filter-intent.ts, saved-filters.tsx, their Events/
Investigations callers, scoped CSS and the active reference preview. Test changes
are the saved-filter client/native files, existing fixture/users/audit/identity observers
and one auth-rate integration case; package.json extends the existing client test
command. No production API/forwarder/contract/migration/dependency change. UI/API/
privacy/ADR, risks, sprint/backlog/roadmap, quality, traceability and continuation
records are updated; CONTENTS.txt is regenerated by the existing handoff helper.

Actual commands include pnpm test:client, pnpm format:check, python scripts/mg.py
lint, pnpm build and python -m scripts.app_e2e. Focused native runs select the
saved-filter file, keyboard reproduction and repeated user lifecycle cases. Three
selected real PostgreSQL auth-rate cases pass. Source scanning uses the existing
detect-secrets filters, without new exemptions; final changed-path scanning and
handoff/private/stash/source proofs are recorded before committing. Build
and browsers run sequentially. Exact exits/times/log paths are in the local
artifacts/checkpoint98-* receipts; failed attempts remain available.

## Environment and remaining work

Docker/API/worker/web stopped between continuations. Existing Docker Desktop and
the existing developer/test containers were restored. Current schema remains
0019_saved_filters, with no migration/reset/reseed. Ignored private-file hashes
and the original user stash match the prior checkpoint. Only confirmed missing
owned API/worker/web tasks were restored with sanitized runtime values and AI
disabled. All13 doctor checks pass. Launcher PIDs API28448/worker15720/web28856
are in checkpoint98-local-services.json; revalidate actual identity before acting.

Local checkpoint acceptance is complete; the requested checkpoint commit records
it. Next MG-097 safe richer notes remains, followed by all other
retained implementation/release commitments. R-003/006/014/024/026/027/028 and
existing R-029 runtime findings remain open; finite synthetic tests do not prove
zero defects, clinical safety, certification, production privacy or readiness.
