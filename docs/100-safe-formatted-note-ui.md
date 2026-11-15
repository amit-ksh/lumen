# Checkpoint100: Safe formatted investigation-note UI

Status: locally verified implementation; full release gates remain open.

MG-097/P1; FR-015/016/018/019; NFR-003/004/006/007/010/012.
Extends [checkpoint99](99-safe-note-format-api.md) and
[ADR-0039](adr/ADR-0039-safe-formatted-investigation-notes.md).
The full [retained roadmap](28-implementation-roadmap.md) remains required.

## Design and implementation plan

Keep plain text as the default and preserve the existing literal-note workflow.
An explicit Markdown choice enables structured human annotations. Reuse the
existing workflow dialog, normalized 4,000-scalar bound, session/role fencing,
original operation reference and exact retry logic. Markdown requires a separate
review step with immutable normalized source and the rendered preview before
explicit save; editing review returns to composition without a request. Preview
and recorded notes share one maintained CommonMark renderer. Skip raw HTML,
unwrap links to text, omit image/media nodes and prevent resource requests.
Map all source headings to the surrounding note's heading level. No raw HTML,
custom parser, plugin system, upload, external AI, clinical input or device action.
Use current light tokens, large labelled Hugeicons, native labelled format choice,
focusable review heading and responsive wrapping. Recorded Markdown exposes its
original source and format; old plain notes remain literal.

Scope reaches workflow intent validation, note composer/dialog/retry/review,
recorded activity, shared rendering, CSS, pinned renderer manifest/lock, generated
prototype copy through its existing sync task, reference mockup, client/browser
coverage and state/traceability. API/migrations/telemetry/authority remain the
accepted checkpoint99 implementation. A renderer dependency is necessary for the
agreed CommonMark contract; do not implement a bespoke parser.

1. Add a real browser red showing the missing format/review/rendering workflow.
2. Inspect and pin the maintained renderer and its dependency/security evidence.
3. Implement explicit format validation and immutable review before Markdown save;
   reuse the same safe renderer for review and persisted note presentation.
4. Verify formatting/plain coexistence, malicious HTML/URLs/media with zero egress,
   original source/retry/readback, invalid format/Unicode limits and no early write.
5. Verify all three kinds and allowed roles, current authority/unmount behavior,
   keyboard/focus, Axe, light desktop/mobile containment and screenshots.
6. Run applicable client, contract/static/format/build/dependency/secret gates and
   complete browser regression; preserve local data/private files/user stash.
   Record actual failures, corrections and next issue IDs, then checkpoint commit.

No database migration or developer-data rewrite is needed. Existing notes keep
persisted formats; rollback may return to escaped literal rendering without
rewriting source. Full issue/sprint/release/application completion needs separate
scope-wide evidence. External provider/capture/production gates stay unchanged.


## Actual progress

The real desktop browser red fails because the existing dialog has no Note format
control; the disposable schema/services clean up. The implemented UI now offers
explicit plain/Markdown selection, immutable normalized source and preview review,
explicit reviewed save, edit-draft focus and original-intent retry. The same
allowlisted renderer presents review and persisted notes, with source disclosure.
Plain requests retain omitted format and literal display. All source headings map
to the local heading level. No API/schema change is needed.

Public npm metadata identifies react-markdown10.1.0, MIT and React>=18; it is pinned
and installed through the existing pnpm workspace (79 graph additions). The
maintainer's [options](https://github.com/remarkjs/react-markdown#options) document
skipHtml, allowedElements and unwrapDisallowed. No raw HTML/plugin handler is
added. Existing lock resolution retains the other direct version pins. The pnpm
JSON audit passes with536 dependencies and zero advisories at this observation.

An initial typed test attempted to manufacture network/sensor records from a
manual-incident fixture; TypeScript correctly rejected that invalid union shape.
The corrected manual fixture and all308 client cases pass. Real fetched records
provide the all-kind browser coverage. The initial desktop/mobile renderer check
incorrectly included the application's own Hugeicons SVG; its exact failure is
recorded. Scope the security assertion to note content, retaining its prohibition
on source-created SVG. Expanded all-kind/role, viewer/reload and response-loss
checks are running; acceptance remains unproven. All local source/log receipts are
under artifacts/checkpoint100-*. Developer data, private files and stash remain
subject to final preservation checks; no reset/reseed or provider enablement.


The expanded16-case desktop/mobile run is terminal: both exact formatted retry
cases pass; two source-review cases reproduce Axe scrollable-region-focusable,
and12 writer-to-viewer cases fail in test setup because sign-in is attempted
without signing out. All resources clean up. Add native keyboard focus to both
source boxes, and perform actual sign-out before viewer sign-in/reload. The
corrected tests retain literal plain/Markdown coexistence, all three kinds and
writer roles, plus reviewed Markdown revocation and 4,000-scalar keyboard/source
scroll acceptance. A guarded edit stopped on an indentation mismatch after only
the two source-focus edits; inspected files before applying the remaining test
changes. No result from this failed/mixed-stage work is treated as acceptance.
All308 client cases pass again. Static/type/format/build gates are now running
before the next browser run; never mutate source during browser acceptance.


## Corrected gates and presentation review

All308 clients pass with no skipped/cancelled cases. The complete static gate
passes in118.68s (Ruff, formatting, mypy142 source files, ESLint, Next typegen and
tsc), format check in5.94s and production build in44.16s. The existing prototype
sync and strict API drift checks run through the normal prebuild hook. All13
local readiness checks pass in3.17s; no API/worker/database restart or data write.
The package registry integrity equals the pnpm lock entry, and all previous
direct dependencies/configuration stay identical after excluding the one new
renderer. Private-file hashes and the original stash match the pre-change record.

Corrected browser run: desktop source review passes Axe and no-egress assertions;
both reviewed-draft revocation paths pass. A new exact-label filter selector does
not match the implicit native label; the existing semantic combobox convention
corrects it. The next run also passes manual writer-to-viewer reload, then finds
that automatic investigation titles are intentionally shared across records.
Select the first record in the same filtered order and require the exact fetched
incident ID and kind from the real detail response. These two changes touch only
browser test setup/locators, leaving the statically checked/built production code
unchanged. Prior runs remain failed/partial, not acceptance. The22-case corrected
run is currently live against its406-file source ledger.

Inspected the actual desktop source-review screenshot: the existing light modal,
large outline icons, source scroll box, formatted preview, wrapped text and
explicit save/edit/cancel actions are consistent with the reference. Mobile and
complete native regression evidence remain required before acceptance.


The exact-identity run passes seven desktop cases including all three admin kinds
and analyst manual write/viewer reload. Its next assertion detects shared note
history with identical strong text across roles. Make synthetic note text unique
per role and browser project rather than weakening the assertion to an arbitrary
match. The current22-case run retains all previous negatives and lifecycle checks.
These test-only fixes do not alter any production source or accepted build input.


## Targeted native result

The corrected22-case desktop/mobile run is terminal and passes in125.38s, with
zero retries and owned cleanup. Both writer roles and all three kinds roundtrip
Markdown through actual APIs and viewer reload. Literal plain content coexists;
source/review edits cause no early write. HTML/SVG/active URLs/media are absent
from rendered content, zero supplied external requests occur, and document script
state remains unchanged. Both reviewed role/deactivate revocations clear drafts.
Committed response loss retries the frozen source/format even if a disabled DOM
field is tampered with, without duplicate effects. 4,001 emoji are rejected before
write; all4,000 roundtrip unchanged with keyboard source scrolling/save and Axe/
viewport checks. Desktop and mobile actual screenshots were visually inspected;
four images are preserved under artifacts/checkpoint100-*-review/recorded.png.

Complete native application regression now runs against the same406-file source
ledger. No source, prototype generation, build or typegen may change during it.
Final results/scans, eight protected inputs (the reviewed pnpm lock is intentionally
updated), source/private/stash fences and inventory/links remain required before
checkpoint commit. No fresh full backend/capacity/image/fresh-machine/remote CI or
independent release acceptance is claimed from this UI-only increment; the API,
migrations, Python tasks/dependencies, contracts and telemetry are unchanged.


Whole-source scan is terminal and passes668 files/zero findings in188.3s. The
handoff checks674 inventory paths/558 links, seven unchanged protected inputs plus
the intentionally reviewed pnpm lock, three patch hashes,406 source hashes and
all private/stash fences. Complete244-case native regression remains live at
session94916; do not duplicate it. Final handoff/status documentation edits still
need the changed-file scan before staging and the requested checkpoint commit.


## Additional normalization finding before commit

Read-only review while the full regression is frozen finds that the shared
workflow-intent text validator and PlainField count use JavaScript trim(). Unlike
the actual API's StringConstraints stripping, that retains U+0085 and removes
U+FEFF. A direct synthetic AddNote probe confirms that NEL/EM-space boundaries are
removed while FEFF boundaries remain. Review can therefore display source that
is not the persisted canonical source; FEFF can also be miscounted at the bound.
The current244-case compatibility run must finish unchanged, but cannot establish
this missing invariant. Before committing, reproduce the exact browser review/
storage/count mismatch, fix normalization once in the shared workflow path and
counter, test both formats' canonical whitespace and full FEFF scalar boundaries,
and rerun relevant gates and full browser acceptance on final frozen source.
No schema/receipt/migration change or rewrite of existing notes is needed.

Read-only MG-105 readiness research also confirms the currently installed/latest
React7.37.5, jsx-a11y6.10.2 and import2.32.0 packages still declare support only
through ESLint9. ESLint10.15.0 is current and9.39.5 is EOL under the official
[version policy](https://eslint.org/version-support/). React-hooks and TypeScript
plugins support10, but that does not establish support for the other three.
Preserve the current rules and keep MG-105 open; no dependency changes are made
from this investigation. Public registry/local manifest observations are retained
in artifacts/checkpoint100-next-eslint-readiness.json.


The first complete244-case native run is terminal and passes in824.15s, zero
retries and owned cleanup, with all406 source hashes unchanged. It is complete
compatibility evidence for that source, not proof of the subsequently found
canonical whitespace invariant. The new actual browser red fails as expected:
UI count11 versus canonical8 for NEL/EM-space-wrapped NFC text (32.77s, cleanup).
Only then is normalizeWorkflowText added once and reused by validation/counter,
using Unicode White_Space boundaries while retaining CRLF/NFC. It preserves FEFF
and strips NEL in the same way as the API. All309 client cases pass in4.98s,
including both formats' empty-NEL, FEFF preservation and exact4000/4001 boundaries.
The real four-case desktop/mobile canonical review/storage green is live at32636.
Fresh corrected static/build and complete248-case browser regression still need
actual evidence; do not reuse old production-source gates as proof of this fix.


## Bounded editor cost and final acceptance run

The canonical whitespace green passes all four desktop/mobile plain/Markdown
cases in51.19s, including exact reviewed/persisted source and4000/4001 boundaries.
The first corrected static/type/format/build/readiness gates also pass. A bounded
raw-editor input (60,002 scalars, within the65,536 input allowance) then reveals
expensive trailing-class backtracking: actual Node normalization2,248ms and real
desktop fill3,401ms. Oversized source still stays local and unchanged, but the
input handler blocks unnecessarily. Preserve the actual measurement rather than
adding a flaky timing threshold to functional acceptance.

Replace only trimming with a linear scan of the two Unicode White_Space edges.
NFC/CRLF, FEFF/NEL semantics, original intent/receipts, API and stored notes remain.
Both-format client checks additionally cover long interior whitespace rejection
and a65,001-scalar boundary-spaced draft reducing to one character. All309 clients
pass again. All six actual desktop/mobile Unicode and oversized cases pass in
76.56s, with owned cleanup. Same Node normalization rounds below1ms; actual fill
measures116ms desktop/36ms mobile. These are finite local observations, not an
application throughput/production SLA or substitutes for MG-099 capacity work.

Fresh final static/type checks28.51s, format12.13s, build26.95s and13 readiness
checks3.14s pass on the linear implementation. Complete250-case native acceptance
is now live at11058 against its final406-file hash ledger. Preserve source and
poll that handle; final receipt is checkpoint100-final-native.json. Final scans,
hand-off/status results and the requested local commit remain required.


Corrected-content security fence: all23 intended changed files pass the standard
secret scanner with zero findings in21.02s. Its406 final tested source hashes,
three private-file hashes and original stash match. The scan stores content hashes
so the final documentation delta can be scanned after recording the terminal
native result. No source changes are made during complete250-case acceptance.


## Final-run navigation resource failure and unchanged confirmation

The final250-case run is terminal with231 passes, one mobile settings navigation
failure and18 not run (1,120.21s driver), with owned cleanup and all406 source
hashes unchanged. Page.goto('/') fails ERR_NO_BUFFER_SPACE before the application
loads. The following password-masking cleanup also loses its navigation context.
Record both failures; do not weaken assertions, enable retries or claim a complete
green run. No implementation/configuration changes follow this observation.

The actual failed settings viewer/analyst journey then passes three repetitions
on the same source in50.1s, with zero source changes and owned cleanup. The
[Chromium Windows error mapping](https://raw.githubusercontent.com/chromium/chromium/main/net/base/net_errors_win.cc)
identifies WSAENOBUFS, while the
[error definition](https://raw.githubusercontent.com/chromium/chromium/main/net/base/net_error_list.h)
describes socket-buffer unavailability. This identifies the reported OS failure,
not its proven root cause. Independent post-failure reads show925 TIME_WAIT,
69 established,33 listening,5 CLOSE_WAIT and54 bound connections; dynamic IPv4 TCP
range49152/16384. Free physical memory is3,535,088KiB and free virtual10,478,144KiB.
Those observations are after cleanup and do not prove the failure-time state.
No registry/network setting, unrelated application or broad process group changes.

Complete250-case unchanged confirmation is live at19908 with the same406-file
ledger, zero retries and all original assertions. The exact3-case repetition is
not a substitute for this complete gate. Keep the socket event and remaining
MG-099/release resource assurance visible even if confirmation passes. Actual
confirmation results, final documentation delta scan and commit remain required.


## Explicit session-entry setup correction

The unchanged250-case confirmation stops after117 passes, one desktop user-test
startup failure and132 not run (627.29s), with owned cleanup and source unchanged.
A session-read ECONNRESET yields the correct fail-closed Session unavailable UI;
the old fixture incorrectly assumes the sign-in fields always appear. A real
browser red injects the dropped read and reproduces that30s wait (64.35s driver).
Add one shared openSignIn fixture helper and update all ten callers, preserving
all role/HTTP/credential assertions and existing diagnostics. It chooses the
existing explicit Sign in control once when needed; it does not retry reads,
navigation, authentication submissions or business mutations. Both desktop/mobile
cases pass in45.67s and assert exactly one failed read and one fresh login.

The first broad shared-helper run stops after12 passes on Checking your session,
239 not run (120.53s). Its original visibility condition was not captured. Match
the existing successful native foreground-after-navigation sequence and visible
state assertion; preserve the original30s field-wait budget rather than the new
helper's tighter15s assumption. Add bounded public lifecycle/resource diagnostics
that rethrow the original failure, without credentials, headers or payloads.
All six actual desktop/mobile late-response,20-tab foreground-navigation and
explicit-fresh-login cases pass in100.72s, cleanup/zero retries. All309 client/type
checks pass. Production UI/API/contract/build inputs are identical; only test
setup changes after the accepted production static/build gate. Existing Session
Provider guard and unavailable-state policy are not modified.

Complete252-case verification now runs at65116 against its406-file settled ledger.
Final33-file scan, handoff, terminal acceptance/status and checkpoint commit remain.
The user's later do-not-stop instruction revokes the earlier conditional stop;
keep the full goal and four-hour continuation active after the checkpoint.


## Isolated service recovery after host interruption

The settled252-case launch fails before creating a schema in6.58s because the
existing test database container is stopped. It produces no browser acceptance.
Inspect the existing mediguard-tests/db-test identity and exact pinned image,
start only that stopped container, and verify healthy. No recreation, developer
volume/data/reset/reseed or private configuration change. The recovered complete
252-case run uses the same406 source hashes, zero retries and owned teardown;
its log/receipt are checkpoint100-recovered-native.* and live handle81009.
Developer API/worker/web are absent after the host interruption and still need
safe restoration/readiness following this native run, without touching its Next
output. The latest instruction keeps the goal and continuation active.


## Complete-run assignee paging correction

Recovered native acceptance stops with127 passes, one mobile manual-investigation
assignee timeout and124 not run in519.91s driver, with owned cleanup and unchanged
406 source hashes. The early-stop summary also records one outside-test error.
All126 desktop cases pass. The mobile snapshot has ten real eligible people,
including the seeded admin, and an enabled Next button after the test's ten-page
loop. The API orders by created_at/id descending; desktop journeys create enough
eligible people to move the seeded analyst beyond the hard-coded search limit.
This is a test assumption, not evidence that the API or picker drops the person.

Replace that loop only with actual authenticated page traversal, requiring200,
a nonempty returned page and the returned first user's radio before proceeding.
An exhausted Next or the original30s journey timeout still fails; the chosen
seeded analyst and every assignment/status/version/history assertion remain.
No production/session/format/source-limit code changes. The next full252-case
run uses no fail-fast and zero retries, so all failures are collected together.
Its frozen406-file ledger is checkpoint100-pagination-source.json, log/result
checkpoint100-complete-native.*, live driver95634. Final acceptance remains open.

The missing developer API/worker are restored after verifying current0020 and
no existing matching tasks/listener. Public live/ready both return200/schema,
AI stays disabled, no migration/reset/reseed/private change occurs. Developer
web3001 waits until native cleanup to avoid shared Next output interference.


## Complete252 result and bounded transport reproduction

The no-fail-fast run executes all252 cases in908.91s driver:251 pass, one desktop
admin/sensor viewer note read fails, zero retries and owned cleanup. All126 mobile
cases pass. The original mobile human workflow finds the seeded analyst on page12
and passes in8.6s, confirming the earlier hard-coded ten-page defect. All406 source
hashes remain unchanged. The single failed view shows the saved note history and
an explicit notes-panel network error, without a logged upstream proxy error.
Its underlying transport cause is not established. Preserve the context at
checkpoint100-complete-note-network-context.md and all four actually inspected,
source/run-start-bound screenshots in checkpoint100-complete-screenshots.json.
This is complete execution, not an all-green acceptance result.

Add only bounded test requestfailed diagnostics: local API method, UUID-redacted
path, and a closed net::ERR_* code, at most40 per case. Never include query strings,
authorization/cookies/headers/bodies or arbitrary error text. Existing injected
transport-failure cases exercise that observation path. Give repeated all-kind
annotations a repeat-index label so the same automatic incident can retain every
immutable note without ambiguous duplicate-text locators. Preserve actual save,
viewer reload, source/format, roles and original timeouts/assertions; no automatic
recovery or retries are added. All309 typed clients pass in4.93s. Product/API code
is unchanged. Driver59260 first repeats the exact failed journey ten times per
project, then runs complete252 only if the20-case repetition passes. Source ledger
checkpoint100-transport-source.json; separate transport-repeat/complete receipts.
Final acceptance, scans/handoff and the local checkpoint commit remain required.


## Response-cache assertion race and shared capture correction

The20 exact repetitions finish with19 passes and one mobile failure in276.05s,
zero retries, owned cleanup and406 hashes unchanged. The failure is CDP
Network.getResponseBody/No data found for resource, not the visible notes network
error. Preserve checkpoint100-repeat-response-cache-context.md; the conditional
complete suite does not start. The shared reviewListedCase assertion reads a
browser response body after delivery. Replace it with the existing captureJson
helper, which reads the real upstream body before delivery. Keep HTTP200/id and
add kind equality. Both callers retain their actual navigation, save/reload and
content assertions. No application or request-retry policy changes.

Buffer the last40 safe local API transport facts per test and emit only when the
test fails unexpectedly. This avoids exhausting a first40 log allowance on normal
navigation cancellations, and avoids noisy logs for passing cases. Closed error
codes, UUID-redacted paths and method only; no query/header/body/secret logging.
All309 typed client checks pass in4.91s. Driver74335 runs six exact corrected
repetitions, then complete252 only if those pass, on checkpoint100-capture-source
(406 hashes). Separate capture-repeat/complete receipts retain actual results.
The original intermittent notes transport cause and full acceptance remain open.


All six corrected exact desktop/mobile repetitions pass in65.05s driver (47.1s
browser summary), with zero retries, owned cleanup and unchanged406 hashes.
Complete252 acceptance is now live under74335, started2026-11-15T05:28:47Z, on
that same source. This scoped green is not proof of the original network cause.


## Final observed local acceptance

Complete native application acceptance passes all252 cases in851.11s driver
(13.9m browser summary),126 desktop and126 mobile, with zero retries, no selected
failures/skips, owned cleanup and matching406 frozen source hashes. Exact corrected
repetition passes6/6 in65.05s. All309 typed client cases pass4.91s and final format
passes5.93s. Production static/type28.51s, format12.13s and build26.95s pass on the
same product source; subsequent changes are confined to test setup/assertions.
The source ledger is checkpoint100-capture-source.json; full result/log are
checkpoint100-capture-complete.json/log. Every acceptance job is terminal.

All four final review/recorded desktop/mobile screenshots are copied from this
actual run, checked against its start time/source ledger, hashed and visually
inspected (checkpoint100-accepted-screenshots.json). Light surfaces, Hugeicons,
source wrapping/keyboard scrolling and scoped preview/recorded headings are
retained. The mobile image captures the deliberate scrolled review position;
its original header is above the viewport, with no horizontal layout overflow.
No source-created links/media/scripts or provider requests are introduced.

After native cleanup, restore only missing developer web on configured3001.
All13 actual doctor --services checks pass in5.68s; API/schema/web are ready and
AI remains disabled. Developer schema0020, existing volume, private files and
original stash remain; no reset/reseed/migration, active runtime/capture change,
provider-key use, unrelated application action, push or deployment. Renderer
registry integrity and all preexisting direct pins are rechecked against the lock.

Retain every earlier failure above. The final green run does not prove the cause
of the earlier socket/resource or single notes-read network error. Keep MG-099
prolonged outage/resource qualification and every image/SBOM/retention/independent/
fresh-machine/remote/provider/capture/release gate open. MG-097 workflows are
locally verified across checkpoints97-100; no whole sprint/tier/application closes.
Final changed-content scanning, generated inventory/link/protected-input checks
and scanned-byte staging precede the requested local checkpoint commit. Next:
MG-099 prolonged owned-database outage, preserving the full retained roadmap.


Final33-file changed-content secret scan reports zero findings in8.26s; earlier
whole-source668/zero188.3s is retained. Handoff verifies674 inventory paths,558
relative document links, seven unchanged runtime/fixture/lock inputs, separately
reviewed pnpm integrity/hash, three patch hashes,406 tested sources, three private
files and the original user stash. The final documentation delta is scanned
before reviewed/scanned-index byte comparison and the local checkpoint commit.
