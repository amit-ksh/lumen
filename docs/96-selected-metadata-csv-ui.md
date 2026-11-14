# Checkpoint96: Selected metadata CSV browser delivery

Status: locally verified browser/application increment. Full application regression
passes all 200 cases with zero retries in 10.6m; services and route activation
are verified. Scope: FR-023/MG-082, FR-018/019 and MG-061/021,
NFR-006/007 and R-030 under [ADR-0037](adr/ADR-0037-selected-metadata-csv.md),
following the verified [CSV API](95-selected-metadata-csv-api.md). Preserve every
other commitment in the [roadmap](28-implementation-roadmap.md).

## Operator behavior

Analysts/admins can select visible rows on Network events or Incidents and choose
Download selected CSV. Select-all applies only to the current page; mixed
selection has a native indeterminate checkbox. Clear selection is explicit.
Selection resets on paging, filter application, refresh, record navigation and
session transitions. Viewer incident tables retain their read access without
export controls; the server independently rejects viewer preparation.

The light neutral/green surface, existing 44px controls, 24px Hugeicons download
symbol, readable labels and bounded table scrolling follow DESIGN.md and the
supplied reference direction. No prototype button is presented as a real export.
Singular counts and mobile wrapping were reviewed in actual screenshots.

Preparation uses the existing generated cookie/CSRF client with no automatic
retry. Before creating a file, validate the closed receipt, exact resource and
ordered (kind,id) selection, fixed filename/MIME/column version/synthetic scope,
row count, actual UTF8 byte length, reviewed header/BOM/CRLF and content SHA256.
Malformed or mismatched replies never create a download. The header/hash checks
bind bytes to the receipt; they are not independent attestation of server facts.
The server's real PostgreSQL tests verify the selected CSV rows and escaping.

Pending selection controls are disabled, and a synchronous in-flight guard stops
immediate duplicate activation. Synchronous layout cleanup aborts preparation
when its view closes. After asynchronous byte/hash verification, mounted state,
abort state and the exact current session snapshot are checked again. A late
navigation/sign-out reply cannot download or acknowledge earlier authority.
The file uses verified bytes in an ephemeral Blob URL, revoked on the next task;
CSV content is not cached in component state, local storage or session storage.

Success says download requested and directs the user to browser downloads. It
does not claim delivery, persistence or deletion. Copy guidance states synthetic
metadata, preparation audit and local-file/text-marker limitations. External
spreadsheet editing/reopening remains [R-030](12-risk-register.md); no universal
formula-safety or browser-memory-erasure claim is made.

Administrators can inspect export.prepared in the existing audit workspace,
including resource/count/column version and selection/content hashes. The detail
states that preparation does not confirm delivery/deletion and that selected IDs
and CSV content are absent. Existing audit records retain their exact projection.

## Evidence so far

All 276 client cases pass, including 29 new cases covering canonical/duplicate/
wrong-kind/oversized selections, exact UTF8 bytes and malformed/mismatched files.
Formatting, frontend types/lint and production build pass. No API/schema,
dependency, lock, active Zeek/runtime or fixture change is needed.

All 22 targeted Chromium desktop/mobile cases pass with zero retries in 1.1m:
actual event downloads and minimized audit facts; all three incident kinds and a
formula-like Unicode title; filter/refresh/detail/page resets; viewer UI/API
denial; schema-valid wrong-selection/modified-content rejection without retry;
immediate duplicate activation; and held real preparation replies after
navigation/sign-out. Real saved bytes match the receipt and SHA256. Axe reports
no violations on the checked event/incident screens, and no document overflow.
The full application regression also checks the new audit-detail accessibility.
Actual desktop/mobile event/incident screenshots were inspected.

Three initial targeted attempts exposed new test-selector assumptions: a closed
native audit disclosure, an exact wrapped-label match for a combobox, and the
framework's separate route-announcer alert. Tests now open the actual disclosure,
use real combobox accessible names and scope the unchanged rejection assertion
to the CSV group. No assertion, timeout, retry, rate limit or authorization was
weakened. Logs/contexts remain under artifacts/checkpoint96-*.

The first complete application run stopped after 28 passes when an existing
baseline cross-tab test's new page stayed Checking your session. Its original
platform event ordering is unconfirmed. The exact isolated test passes twice;
the same 29 preceding desktop workflows pass. A repeated setup-account probe
passes five cases then reaches its unchanged login budget; that rate defense is
retained. No baseline assertion, retry or timeout was modified.

A deterministic real-browser analogue proves a concrete missing-notification
path: initial hidden access correctly blocks reads, but a later visible state
without another event remains stuck. The new case fails before the correction.
One checking-only timer reuses the existing guarded/coalesced read-only restore
and stops on terminal state/unmount. All 12 focused lifecycle cases pass in 43s,
including a controlled 5s clock advance proving no automatic retry after a
terminal unavailable result. Hidden/remote-transition and late-authority guards
remain checked. This fixes the reproduced path without claiming capture of the
original platform event order. Temporary diagnostics were removed.

Final client/format/types/lint/build checks pass again. Local API/worker/web were
restored after an external environment stop using their existing commands and
sanitized environments. The persistent DB volume and private file hashes remain
unchanged; no migration/reset/reseed. Public API readback confirms 71 operations,
the real export route and anonymous HTTP401; all 13 doctor checks pass. No
authenticated verification export is written into the preserved developer DB.

The final complete maintained application regression passes all 200 cases in
10.6m with zero retries and owned resources cleaned. This includes the original
baseline assertions and new audit-detail Axe/overflow checks on both viewports.
The final source snapshot still matches. Log/proof:
artifacts/checkpoint96-full-app-confirmed.log and checkpoint96-full-app-proof.json.
Four final screenshots are retained as artifacts/checkpoint96-{events,incidents}-
{desktop,mobile}.png; the final mobile view was visually confirmed after count
polish. Existing source/lock/runtime inputs remain unchanged outside this UI.
Backend functional coverage remains checkpoint95's 1,317 selected cases; no
unchanged full PostgreSQL rerun is claimed. Final secret/inventory/staged receipts
accompany the checkpoint commit. Capacity, remote CI, fresh-machine/independent release and existing
Zeek/advisory/retention/provider/capture gates remain open. External AI stays off.

## Next retained work

Continue MG-097 saved filters/richer notes and all other P1/P2 work. CSV acceptance alone does not close CP9/CP10, a whole sprint or
the application goal. No deployment, push, image activation, production capture,
device control or external provider request is part of this increment.


Inspected: requirements/roadmap, ADR-0011/0012/0037, DESIGN.md/PRODUCT.md and the
existing reference direction; generated API transport/validators, list/detail/
paging/session/audit callers, manifests, migrations, services and native fixtures.
Plan: implement the existing selected-file contract in current tables, verify
receipt/lifecycle security and real bytes, resolve observed regressions, restore
only missing local services, then record acceptance and commit.
Changed: shared CSV intent/byte guard and selection controls; event/incident
selection and count copy; minimized audit detail; pending-session recovery and
its native regression; the existing client-test caller, meaningful client/native
tests and affected UI/API/privacy/risk/traceability/environment/roadmap records.


Commands actually run: `pnpm test:client`, `pnpm format:check`, `pnpm typecheck`,
`pnpm lint`, `pnpm build`; the targeted CSV and session modules through
`python -u -m scripts.app_e2e ... --max-failures=1`; and the final complete
`python -u -m scripts.app_e2e --max-failures=1`. Final local services use the
existing `python scripts/mg.py api`, `worker-follow` and `web` tasks with sanitized
environments. `python scripts/doctor.py --services` verifies the configured origin.
The setup guide's hardcoded port statement was corrected to WEB_ORIGIN authority.
Unchanged backend/capacity/dependency/image/remote/independent gates were not
rerun or inferred. All remaining project features and original approval gates
remain required.
