# End-to-end walkthrough findings (isolated instance)

Scope: `docs/e2e-testing-guide.md` walked against web `http://127.0.0.1:3010` and API `http://127.0.0.1:8010`. Roles: viewer, analyst, admin. No source or test files were changed and nothing was committed.

Method: Playwright scripts (Chromium, desktop 1366x900 and mobile 390x844) plus HTTP checks through the signed-in browser session. Passwords were read at runtime from the local demo credentials file and never written anywhere.

Lab state changed by this pass (disposable instance only):
- Reviewed fixtures `metadata-v1-normal`, `metadata-v1-new-peer`, `metadata-v1-failures` run with `--api-port 8010` set explicitly. The forwarder defaults to port 8000, which was not used. Each returned `complete`, giving 8 events, alerts NET-001, NET-002, NET-003 and SYS-001.
- One manual investigation titled "QA walkthrough probe ..." created (HTTP 200).
- One plain-text note saved to it (HTTP 200).
- One selected-metadata CSV downloaded (HTTP 200).

Result legend: PASS = checked and matched the guide. FAIL = defect recorded below. BLOCKED = not executed in this pass, so it is unverified rather than passing.

## Coverage table

| Guide section | Role | Result | Notes |
| --- | --- | --- | --- |
| Sign-in, sign-out, signed-out access | all | PASS | Signed-out `/auth/me`, `/events`, `/devices` return 401. Sign-out returns to the sign-in form. Wrong-password and cross-context revocation not run. |
| Sign-in and roles (navigation) | viewer | PASS | Shows Overview, Devices, Sensors, Capture segments, Alerts, Incidents, Baselines. Users, Audit, Settings and Network events absent. `/events`, `/audit-events`, `/users`, `/settings`, `/audit/verify` return 403. |
| Sign-in and roles (navigation) | analyst | PASS | Adds Network events. Users, Audit, Settings absent. `/events` 200. `/audit-events`, `/users`, `/settings` 403. |
| Sign-in and roles (navigation) | admin | PASS | All 11 entries present. `/users`, `/audit-events`, `/settings`, `/audit/verify` 200. |
| Inventory and attribution | viewer, analyst | PASS | Device list 3 rows, matching API total of 3. No register or edit controls. |
| Inventory and attribution | admin | BLOCKED | Read-only list checked (3 devices). Register, edit and archive not executed. |
| Sensor administration | viewer, analyst | PASS | Sensor list matches API (1 sensor). No register control. |
| Sensor administration | admin | BLOCKED | List checked. Register, rename, rotate and revoke not executed. |
| Baselines | viewer, analyst | PASS | Device scope list renders. No draft control. |
| Baselines | admin | BLOCKED | Device scope list renders. No draft-approval control is visible before a device is chosen. The publish path was not located or run. |
| Rule checks and evidence counts | all | PASS | After fixtures: 8 events, 4 alerts (NET-001, NET-002, NET-003, SYS-001), 3 network incidents. UI counts match API totals. Overview cards match summary API. |
| First investigation (alert and evidence) | viewer, analyst, admin | PASS | `GET /alerts/{id}/evidence?kind=network` returns 200 for all roles. |
| Incidents and notes (create and note) | analyst | PASS | Create manual investigation 200. Plain note save 200. |
| Incidents and notes (assign, resolve, reopen) | analyst | BLOCKED | Not executed. |
| Incidents and notes (viewer) | viewer | PASS | Investigation list and detail readable. No create, note or download controls. |
| CSV export | analyst | PASS | Export 200. File has BOM, quoted headers, 9 lines. |
| CSV export | viewer | PASS | No download control. `POST /exports` returns 403. |
| Saved filters | viewer, analyst, admin | PASS | Saved-filter list reads 200 for each role. Create, replace and delete not executed. |
| Investigation assistance | analyst, admin | BLOCKED | Not executed in this pass. |
| Retention settings (read) | admin | PASS | Settings retention sections render. Retention heartbeat, credential and session previews return 200. |
| Retention settings (read) | viewer, analyst | PASS | Settings absent. Retention endpoints return 403. |
| Retention edit dialogs | admin | FAIL | Dialogs open and cancel with Escape, but focus escapes the dialog. See WT-001. |
| Investigation holds | admin, analyst, viewer | BLOCKED | Hold endpoints not called. |
| Audit and settings | admin | PASS | `GET /audit/verify` 200. Audit history includes `incident.created`, `incident.note_added`, `export.prepared`, `alert.created`, `user.created` and others. Workspace label dialog opens and closes on Escape with focus restored. |
| Audit and settings | viewer, analyst | PASS | Audit and Settings 403. |
| Monitoring navigation (overview) | all | PASS | Overview counts match summary API. No forbidden clinical or compliance wording found. |
| Keyboard focus | all | FAIL | Every tab stop has a visible 3 px outline. Dialogs trap nothing. See WT-001. |
| Mobile layout at 390 px | all | FAIL | No page-level horizontal overflow on any section. Nav strip and tables scroll inside their containers. See WT-002. |

## Defects

### WT-001: Modal dialogs do not trap keyboard focus, and closing on focus loss discards typed text

- Severity: medium
- Roles: analyst (Incidents > Create manual investigation), admin (Settings > Edit workspace label, Edit retention policy; Users > Create workspace user)
- Steps:
  1. Sign in as analyst. Open Incidents.
  2. Click "Create manual investigation". Type a title in "Investigation title".
  3. Press Tab repeatedly.
- Expected: focus stays inside the dialog (Cancel and Save human action cycle), and typed text is kept until the user cancels or saves.
- Actual: Tab moves focus from "Save human action" to `BODY` (4th press). On the 5th press the dialog is gone. The typed title is lost. Same sequence reproduced for the admin dialogs listed above (dialog closed after 4 to 8 Tab presses).
- Evidence: `C:\Users\<user>\AppData\Local\Temp\claude\mg-walkthrough\dialogdraft.js` output shows `dialogOpen: false` at Tab 5 and `focus: BODY` at Tab 4. Probe output for admin "Edit workspace label" shows `BODY` stop then `DIALOG_GONE_AFTER_TAB_4`. Screenshots saved as `d-analyst-incidents-create-manual-investigation.png` and `d-admin-settings-edit-workspace-label.png` in the same folder. HTTP and console: no errors, only the expected signed-out 401.

### WT-002: Primary navigation and wide tables at 390 px only reveal content by horizontal scroll, with no visible cue

- Severity: low
- Roles: all (checked as viewer and admin)
- Steps: sign in, set viewport 390x844, view Overview, then Alerts or Incidents.
- Expected: all navigation entries reachable with an obvious affordance, or a wrapped or stacked layout.
- Actual: no page-level overflow (`scrollWidth` equals viewport width). The nav `<nav>` element has scrollWidth 734 vs clientWidth 350, so "Network events" and "Settings" are off-screen with no scroll indicator. "Recently recorded alerts" table is clipped at "Rule / evidenc". Keyboard focus still reaches off-screen items.
- Evidence: `C:\Users\<user>\AppData\Local\Temp\claude\mg-walkthrough\w-admin-overview-mobile.png` and `w-viewer-alerts-mobile-focus.png`. Scroll-container measurements in the focus probe output.

### WT-003: Section loads send duplicate API requests that are aborted (net::ERR_ABORTED)

- Severity: low
- Roles: all
- Steps: sign in and click through Overview, Devices, Alerts, Incidents, Settings in sequence.
- Expected: one request per resource per navigation, no aborted requests.
- Actual: every resource is requested twice on load (`/dashboard/summary`, `/alerts`, `/workspace/context`). One of each pair is aborted (`net::ERR_ABORTED`). Matching 200 responses are logged. Possibly a development-mode double-mount effect; not confirmed against a production build.
- Evidence: `desktopLog.failedRequests` in `C:\Users\<user>\AppData\Local\Temp\claude\mg-walkthrough\result-admin.json`. Each aborted URL also has a 200 response in the same session.

## Not defects (checked)

- Signed-out 401 on `/api/v1/auth/me` appears as a console error. The guide expects it.
- Overview footer wording "No clinical interpretation" and "does not establish clinical condition" is a disclaimer, not clinical advice. No forbidden phrases in the AGENTS.md list were found in any section.
- Saved-filter and alert-evidence 422 responses seen during early probing were my own requests missing the contract's required `resource` and `kind` query parameters. With them, all roles return 200.

## Counts

- Defects: 0 high, 1 medium (WT-001), 2 low (WT-002, WT-003).
- Blocked (not executed): admin inventory, sensor and baseline writes; incident assign/resolve/reopen; saved-filter writes; investigation assistance; investigation holds.
