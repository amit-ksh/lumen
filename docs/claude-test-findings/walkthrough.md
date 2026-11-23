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

## Round 2

Scope: finish the round 1 BLOCKED areas on the disposable instance (web 3010, API 8010). Method: HTTP calls to the API with a session cookie and the CSRF token (Origin `http://127.0.0.1:3010`), one fresh session per role, plus Node Playwright presence probes in the web UI for control visibility. Each state-changing step was run once for the allowed role and at least once for a denied role. Denied calls returned 403 (or 404 for other owners' saved filters) and were re-read afterwards to confirm no change. Scratch scripts were in `C:\Users\<user>\AppData\Local\Temp\claude\mg-walkthrough\r2\`. No source or test file was changed and nothing was committed.

Lab state changed by this round (disposable instance only):
- Capture segment `qa-r2-seg-1`, devices `QA-R2-DEV-1` (renamed, then archived), static mapping for DEV-PM-01 at 10.20.30.41, baseline revision 2 published for DEV-PM-01 (one probe peer and service).
- Sensor `qa-r2-sensor-1` registered, rotated twice, then revoked (credential status `revoked`); renamed to "QA R2 sensor renamed".
- Incident `c574f175-32af-49c8-bffe-094aad58b6d1` ("QA R2 manual investigation"): assigned, under review, resolved, reopened, two notes, one assistance draft saved as a note, and one investigation hold placed (hold revision 1). The hold was placed as the single explicit approval the guide allows on a disposable lab. It has not been released.
- Saved filters created, renamed and deleted by their owners. No filter remains.
- Users `qa_r2_user` and `qa_r2_user2` created (analyst, then viewer). Both are deactivated. The password for `qa_r2_user` was not retained, so that account cannot be signed in again; it is deactivated.
- Admin retention policy was not changed (version 0 throughout). No retention, cleanup or erasure was approved.

Process note: during the run a generated password and a sensor token were each briefly written to a scratch file (`pw.tmp`, `tok_state.json`) and deleted in the same run. Neither value is recorded in this file or in the scripts. Treat this as a handling slip against the "never write the passwords anywhere" rule.

Coverage table (round 2):

| Area | Role | Result | Notes |
| --- | --- | --- | --- |
| Capture segments: register | admin | PASS | 201. Duplicate slug 409. Invalid slug and empty name 422. |
| Capture segments: register | analyst, viewer | PASS | 403 "Administrator role required", no row created. |
| Capture segments: edit, archive | admin | BLOCKED | No edit or archive endpoint exists in the contract (`/capture-segments` has GET and POST only). Not checked in the UI. |
| Devices: register | admin | PASS | 201. Duplicate asset tag 409. Invalid profile 422. |
| Devices: register, edit, archive | analyst, viewer | PASS | 403 on create, patch and archive. |
| Devices: edit, archive | admin | PASS | Patch 200. Stale version 409. Archive without rationale 422. Archive 200 (list hides it unless `include_archived`). Edit or re-archive after archive 409 `inventory_archived`. |
| Static mapping: create | admin | PASS | 201. Invalid address 422. Archived parent 409 `inventory_archived`. |
| Static mapping: create | analyst | PASS | 403. |
| Sensors: register | admin | PASS | 201. Token is returned only in the create or rotate response. Registry GET and list omit it. |
| Sensors: rotate, revoke | admin | PASS | Rotate 200 twice. Stale version 409. Revoke 200. Credential status shows `revoked`. |
| Sensors: rotate, revoke | analyst, viewer | PASS | 403 on rotate and revoke. |
| Sensors: rename | admin | PASS | 200. Stale version 409. |
| Sensors: rename | analyst | PASS | 403. |
| Sensor heartbeat (bearer) | sensor | PASS | No bearer 401. Bogus bearer 401. Old token after rotation 401. Current token 200. Revoked token 401. |
| Baselines: publish | admin | PASS | 201 (version 2). Stale expected version 409. Invalid peer address 422. Readback shows version 2 as published. |
| Baselines: publish | analyst, viewer | PASS | 403. |
| Baselines: history read | viewer | PASS | 200. |
| Baselines: draft control (UI) | admin | PASS | Found in device detail under "Review baseline in this segment", which round 1 did not locate. Draft is not on the Baselines page. |
| Baselines: draft control (UI) | viewer | PASS | Absent. |
| Baselines: draft control (UI) | analyst | BLOCKED | The analyst probe did not open a device detail, so absence is not verified. |
| Incidents: create | analyst | PASS | 200. |
| Incidents: create | viewer | PASS | 403. Admin API create not run. Admin UI shows the control. |
| Incidents: assign | admin | PASS | 200. Ineligible assignee (viewer account) 422 `invalid_assignee`. |
| Incidents: assign | viewer | PASS | 403. |
| Incidents: status, resolve | admin, analyst | PASS | Under review 200 (admin). Resolve 200 (analyst). Stale version 409. |
| Incidents: status | viewer | PASS | 403. |
| Incidents: reopen | admin | PASS | 200. Stale version 409. |
| Incidents: reopen | viewer | PASS | 403. |
| Incidents: note | analyst | PASS | 200. |
| Incidents: note | viewer | PASS | 403. |
| Incidents: audit appended | admin | PASS | `incident.assigned`, `incident.status_changed`, `incident.reopened`, `incident.note_added` all present. |
| Saved filters: create, read, rename, delete | owner (admin, viewer, analyst) | PASS | 201, 200, 200, 200. Stale delete 409. |
| Saved filters: owner-only | other accounts | PASS | Other users get 404 on get, patch and delete. Listing shows only the owner's filters. |
| Saved filters: events | viewer | PASS | 403 on create and list. |
| Saved filters: apply (UI) | all | BLOCKED | Read-back is verified by API only. The UI apply control was not driven. |
| Investigation assistance: prepare | analyst, admin | PASS | 200. `analysis.mode` deterministic, `reason` disabled (external AI disabled). Status and version unchanged after the draft. |
| Investigation assistance: prepare | viewer | PASS | 403. |
| Investigation assistance: edit and save as note | analyst | PASS | Stale version 409. Save 200, version 7, status still open. Edited draft is readable as a note. The UI edit flow was not driven. |
| Investigation assistance: text check | analyst | PASS | Draft has no control or clinical instructions. Its only "clinical" phrase is the disclaimer "does not establish ... clinical condition". |
| Investigation hold: read | admin | PASS | 200, hold revision 0 unheld, then 1 held. |
| Investigation hold: read | analyst, viewer | PASS | 403. |
| Investigation hold: place | admin | PASS | 200, revision 1. Replay of the same operation 200 with the same receipt. New operation on an already-held case 409 `no_change`. Stale hold or investigation version 409. Receipt lookup 200. |
| Investigation hold: place, receipt | analyst, viewer | PASS | 403 on PATCH and receipt. |
| Investigation hold: UI controls | admin | PASS | Hold panel, "Review place hold" present. |
| Investigation hold: UI controls | analyst, viewer | PASS | Hold panel and place-hold control absent. |
| Retention policy: read | admin | PASS | 200, version 0, all periods null. |
| Retention policy: read, write | analyst, viewer | PASS | 403 on GET and PATCH. Version still 0. |
| Retention policy: approve | admin | BLOCKED | Approval not run. It would be a second approval, and the guide allows only one here. |
| Users: create | admin | PASS | 201. Duplicate username 409. Invalid role 422. Short password 422. |
| Users: create | analyst, viewer | PASS | 403. |
| Users: role change | admin | PASS | 200. Stale version 409. |
| Users: role change | analyst | PASS | 403. |
| Users: role change effect | other profile | PASS | The target's existing session returns 401 after the change. A fresh sign-in shows the new role; `/events` then returns 403 for viewer. |
| Users: revoke sessions | admin | PASS | 200. The target's session returns 401. |
| Users: revoke sessions | analyst, viewer | PASS | 403. |
| Users: deactivate | admin | PASS | 200. Existing session 401. Sign-in 401. |
| Users: deactivate | analyst | PASS | 403. |
| Users: user list | analyst, viewer | PASS | 403. |
| Audit: verify | admin | PASS | 200. `status` verified, `assurance` local_chain_only, head 237. |
| Audit: verify | analyst, viewer | PASS | 403. |
| Audit: event list | admin | PASS | 200 with limit 100 (the contract maximum). Limit 101 is 422. Metadata shows field names only, with no secret values. |
| UI presence: navigation | admin, viewer | PASS | Nav matches the guide. |
| UI presence: navigation | analyst | BLOCKED | First sign-in attempt was rate limited. Detail probe run, but nav presence not recorded. |

Defects: none new in round 2. No defect was confirmed. Numbering continues from WT-003, so the next new defect is WT-004.

Observations (not defects):
- Sign-in is rate limited at about three to four attempts per minute, with `Retry-After: 60` and HTTP 429 `rate_limited`. Tests that sign in repeatedly hit this. The guide says to wait for the window, so this is expected. A UI sign-in right after an API sign-in also failed for the same reason.
- A role change or deactivation invalidates the target user's existing session immediately (401), which matches the guide's revoked and deactivated-session expectation.
- The baseline draft control is only reachable from a device's detail view, which is easy to miss.

Counts (round 2): defects 0 new (WT-001 to WT-003 remain from round 1). Coverage rows: PASS 58, BLOCKED 5 (capture-segment edit and archive, analyst baseline draft visibility, saved-filter UI apply, retention approval, analyst navigation presence). The assistance UI edit and the admin incident API create were not run through the UI or API respectively. They are noted inside their PASS rows and are not counted as blocked.
