# 18 — UI and Interaction Specification

[Checkpoint216](216-audit-epoch-seal-dashboard.md) adds a separate administrator confirmation in Audit history. Show the reviewed range, original head and linked commitment, and recover a verified exact receipt after response loss or reload.

[Checkpoint214](214-audit-epoch-preview.md) adds an explicit read-only epoch preview to Audit history. Present the checked local head, cutoff, verified range and linked counts, and distinguish invalid, incomplete and empty results.

[Checkpoint213](213-device-removal-dashboard.md) connects a separate removal confirmation under the exact approved device preview. The dashboard shows the receipt after independent retained-header verification and refreshes the current inventory scope.

[Checkpoint211](211-retained-device-storage.md) specifies a retained device header for archived inventory with removed display content. Keep historical context available and scope the Baselines selector to a verified device UUID and current label.

[Checkpoint210](210-identity-erasure-preview.md) adds the identity removal preview beside the current matching retention receipt. It displays the exact plan fingerprint, named device field scope and the retained identity and replay policy.

[Checkpoint209](209-identity-retention-approval-dashboard.md) specifies administrator identity consent and receipt recovery in Devices and Settings. The dialog shows scope, timing, fingerprint and operation reference. A recovered receipt shows the reviewed scope and the recorded administrator decision.

## Design direction

The user's pinned direction is light theme with large Hugeicons and the supplied references. [DESIGN.md](../DESIGN.md) fixes the tokens; [active mockup](../references/mediguard-dashboard.html) and [review evidence](30-ui-reference-review.md) describe the prototype. The original Mediq HTML/video are preserved visual references, not clinical feature requirements. The interactive mockup does not implement authorized backend workflows.

Professional, calm and operational. Use clean neutral canvas, restrained security accents and compact but readable data density. Avoid alarmist red for every event; reserve it for material high-severity/error states, amber for warning/uncertainty and neutral for informational. Use existing component system where possible.

## Navigation

Overview · Devices · Sensors · Capture segments · Alerts · Incidents · Baselines.
Administrators additionally use Users, Audit and Settings; analyst/admin roles
have Network events. Server authorization remains authoritative.

## Overview

Show distinct groups: registered demo devices (inventory count, not online/healthy count); sensor heartbeat/health; alerts and open incident count; visibility scope, last event time, unresolved identity count and explicit caveat. Never show green “all devices secure”.

## Device detail

Display profile/mapping, identity source/confidence, observed peers/services, first/last seen, alerts/incidents, active baseline/version/rationale and sensor/capture context. Do not display process names, QNX PID, firmware integrity or clinical health unless a future authorized source actually provides them.

## Alert detail

Show rule ID/version, concise predicate, severity separately from confidence, identity method/confidence, exact event facts, source/receive timestamps, capture scope and related incident. No automatic remediation button.

## Incident workflow

Statuses: Open, Under review, Resolved. Show status history, notes, actor and timestamps. Resolution requires a human note/reason. No AI-only resolution.

The richer-note storage/contract dependency is implemented in
[checkpoint99](99-safe-note-format-api.md) under ADR-0039; it does not implement
formatted composition/preview/rendering. [Checkpoint100](100-safe-formatted-note-ui.md)
locally verifies the dependent light composer/review/renderer with all252 native
cases passing; complete release status remains in the state ledger.
The UI must retain old
plain notes literally, make new formatting an explicit human choice, preserve
source/format through review and exact retries, and use one safe renderer for
preview and recorded Markdown. Keep the light reference/Hugeicons direction,
current-authority/unknown-outcome fences, normalized4,000-character bounds,
keyboard result focus and desktop/mobile Axe/overflow evidence. Skip raw HTML,
active URLs and media fetching; do not turn annotations into clinical guidance.

Administrators review the retention hold beneath the current investigation
state. Keep the hold revision, resolution time, age basis and latest decision
distinct. An approval names the investigation, both expected versions and the
operation reference. A lost response requires an exact receipt read before new
approval. An explicit retry uses the original reference and reviewed versions.
The light panel uses a 36 px Hugeicon and the shared keyboard approval dialog.
[Checkpoint152](152-investigation-hold-ui.md)

The existing Source retention panel now exposes a keyboard-expandable dependency review for the selected source. The read shows connected source, alert, case, hold and unfinished-source counts. It keeps the current authorization, focus and source-switch behavior. [Dependency review](176-positive-evidence-dependency-review.md)

## Sensor/visibility UX

States: Healthy (recent sensor heartbeat), Stale, Unavailable, Unknown. “Healthy” refers only to sensor process heartbeat, not full capture coverage or device safety. Show capture point/scope.

## Private saved monitoring filters

[Checkpoint98](98-private-saved-filter-ui.md) adds the actual light Hugeicons
panel to Network events, Alerts and Incidents under ADR-0038. Native labelled
controls save only applied predicates, apply a fresh selected version to real
filters/reset pagination, explicitly replace, and confirm deletion. Names are
private to the account/resource, normalized and safely rendered. Viewer alert/
incident preferences remain available; event preferences retain analyst/admin
access. Loading, invalid/unavailable lists, stale versions and unknown outcomes
are explicit. An uncertainty barrier survives applied-filter changes and failed
refresh; only explicit successful fresh review reopens writes. Immediate guards,
unmount cancellation and current-session fences reject duplicates and late
replies. Persistent result announcements retain keyboard focus. The active HTML
contains a disabled preview; complete actual acceptance belongs in checkpoint98
and the state ledger. Safe richer notes and all retained features remain.

The personal retention controls live beside Saved filters. An owner can review
a period, preview the next batch and separately approve removal. The dialog
shows age, role scope, cutoff, count and a receipt reference. Loss of an approval
response keeps the same reference in the active account's browser memory.
Navigation preserves it. A reload uses typed receipt lookup. Viewer access stays
limited to Alerts and Incidents. [Checkpoint147](147-saved-filter-retention-ui.md)

## Accessibility and content

The actual analyst workspace is implemented and verified incrementally in
[checkpoint 53](53-analyst-workspace.md). Overview, original observed peers,
exact event filters, alert evidence/NET-003 witnesses, reverse case membership
and human investigation actions use authorized contracts. Mapping/sensor/user
administration is implemented in checkpoints 55-57; audit is implemented in
checkpoint 59 with acceptance in state. Persistent allowlisted settings and the
minimal all-role workspace header are implemented in checkpoint61; full retained
configuration/release commitments remain in the roadmap.
Backend implementation alone does not complete a UI. The baseline
publish/retire screen is implemented under [checkpoint 54](54-baseline-approval-workspace.md);
its current acceptance evidence is recorded in state.
Human actions retain the original operation and version after an uncertain
response. Only explicit identical retry or current-state review is offered;
conflicts require human review and current-authority changes clear drafts.

Keyboard navigation, visible focus, semantic labels, accessible table headers, severity not conveyed by colour alone, timezone context, safe rendering of observed strings, clear empty/error/stale states and confirmation for baseline change/incident resolution.

## Implemented inventory increment

Workspace Settings and minimal shared context are implemented under
[checkpoint61](61-workspace-settings-ui.md), with actual acceptance in state.
The light Hugeicons screen separates editable presentation from read-only data/
provider/source/retention readiness. All roles read a tenant-owned isolated label;
only administrators see full provenance or approve changes. Current inherited
version0 has no invented actor/time. A fresh review binds tenant/version and
before/after text, requires consent and confirms exact acknowledgement plus full/
minimal readback under current authority. Lost/conflicting/unconfirmed responses
require fresh review without another mutation. Context failure hides old text
and shows unavailable instead of a fabricated workspace label. Keyboard focus,
wrapping, responsive layout and original synthetic markers remain required.

[Configuration retention review](192-configuration-retention-review.md) adds the administrator dependency panel to baseline and mapping history. The light panel uses a 36 px Hugeicon and labelled publication, source-time and retained-evidence facts. Keyboard expansion and read retry stay within the selected revision. [Checkpoint193](193-configuration-retention-timing.md) adds the approved period in Settings and the corresponding read-only timing in history. Timing and evidence dependency labels are separate.

[Live workspace evidence](39-live-inventory-workspace.md) covers login/session, paginated device inventory/detail, admin register/edit/archive, approved mapping and baseline history, and contact/capture declarations. Its navigation exposes these implemented surfaces only; the complete navigation and investigation workflow above remain required. The preserved HTML design preview remains explicitly illustrative. Real browser tests verify mobile scrolling, wrapped untrusted names, keyboard dialog focus, safe text, role/session transitions, conflict/response-loss reconciliation and tested Axe states. Those checks do not establish full-app accessibility or clinical/device-health visibility.

Static mapping and capture-scope administration is implemented under
[checkpoint 55](55-static-identity-administration.md): administrators review full
scope/address/confidence/timing/rationale before approval; all roles retain
immutable history. Capture documentation and configured confidence do not prove
coverage or hardware identity. Fresh validation reads are isolated from the
parent resource cache so opening an editor cannot unmount it. Unknown writes
require current record review; there is no automatic retry. Existing light
Hugeicons surfaces/tokens and original references remain.

Sensor registry/detail and administration are implemented under
[checkpoint56](56-sensor-administration-workspace.md). Contact reason, receipt
sequence, credential status, declared immutable scope/mode/interface and reported
diagnostics have separate labels. Registration/name/credential changes require
full review and consent. One-time delivery is initially masked, explicitly
revealed/copied/discarded, and cleared on session transitions. Displaying it
requires exact current registry confirmation; uncertain writes never replay.
The browser sends no heartbeat to validate delivery. Light Hugeicons styling,
viewport bounds, keyboard focus and safe text remain required acceptance gates.

Administrator-only Users navigation and real account list/detail/review controls
are implemented under [checkpoint57](57-user-administration-workspace.md).
Create requires explicit role/password confirmation; review excludes the password
and identifies the workspace/account. Current-version access changes, no-op
permissions and revocation retain server semantics. Self changes hide the old
workspace and revalidate. Other-user revocation reports the limited operation
acknowledgement, not a session count or permanent ban. Audit APIs are implemented
under checkpoint58 and persistent allowlisted settings APIs/UI under checkpoints
60/61. Broader retained configuration features keep their own gates.

The actual audit workspace is implemented under
[checkpoint 59](59-audit-workspace.md), with final acceptance in state. Admin-only
pages/detail use checked tenant/sequence/filter metadata. Native disclosures
keep optional filters and explicit local verification compact; applied filters
remain labelled while collapsed. Verification never runs automatically. Each
result shows its requested bound, checked count, head/hash and time; verified,
invalid, incomplete and unavailable remain distinct. Local checks cannot exclude
privileged consistent rewrites or verify later appends. Failed reads hide prior
records/results; current session epochs clear pending/late responses. Existing
light Hugeicons, semantic headers, mobile scroll containment and safe text remain.

Baseline capture choices explicitly disable during initial/page refresh and
announce loading. Keep the selected scope and policy/editor mounted while its
independent choice list loads. A placeholder must not look like a verified empty
list. Desktop/mobile actual-response regression and current acceptance belong in
[checkpoint79](79-current-acceptance-refresh.md).

## Selected metadata CSV

[Checkpoint96](96-selected-metadata-csv-ui.md) adds current-page selection to the
real Network events and Incidents tables for analysts/admins. Native labelled
checkboxes, a mixed select-all state, explicit clear, 44px targets and a 24px
Hugeicons download action retain the light reference direction. Selection resets
on page/filter/refresh/record/session changes. Viewers retain approved incident
reads without export controls; server authorization is independent.

The file contains selected summaries at preparation time. Strict receipt,
selection and UTF8 byte/hash checks precede a browser download request. Pending
controls disable duplicate actions; closed views cancel work and late replies
cannot download. Copy guidance explains preparation audit, local copies and text
markers. Success directs users to browser downloads without asserting delivery.
Audit details show minimized preparation counts/hashes with the existing local-
assurance caveat. Actual final acceptance remains in implementation state.

## Source retention

[Checkpoint123](123-retention-settings.md) adds a Settings panel with a 40px Hugeicon and a
separate paginated list of synthetic sources. Policy review shows the old
and requested period, current version and rationale. Source review shows
server readiness and eligible times, the source and completion references,
and the recorded eligibility reason. An administrator reviews and explicitly
accepts irreversible expiry for one source. The status view shows the linked
run, policy revision, phase, available and completed times, and observed
row counts. A failed run requires another explicit review of its current
revision before it can resume.

Current session, tenant and source/run identity checks apply before presentation.
An unconfirmed approval reads the known run ID. Retry and policy conflicts
require current records and fresh consent. Loading, unavailable and protected
states do not enable a write. The reference HTML labels its retention example
as static. Real desktop and mobile acceptance uses an isolated synthetic lab.

## Browser session retention

[Checkpoint130](130-browser-session-retention-settings.md) documents the administrator preview, explicit approval and receipt workflow in light Settings. The cutoff and bounded count appear before consent. An uncertain request keeps its reference and can only be reviewed as the same operation until the receipt or a superseding policy is confirmed. Receipt lookup accepts a known reference after a reload.

## Revoked sensor proof retention

[Checkpoint136](136-revoked-sensor-proof-settings.md) adds a 40px key Hugeicon to the administrator Settings panel and reference mockup. The panel shows the period, shared revision, eligibility cutoff and bounded count. Review, consent and readback bind one erasure reference. The receipt shows the actual count and preserves the distinction between obsolete proof material and the historical credential referenced by evidence.

## Historical heartbeat diagnostic retention

[Checkpoint142](142-heartbeat-diagnostic-settings.md) adds a 40px pulse Hugeicon to the administrator Settings panel and reference mockup. The period, current policy revision and bounded count appear before approval. The receipt reports cleared diagnostics separately from preserved current contact, replay receipts and visibility evidence. An unknown result retains the original reference.

## Closed investigation retirement

In Settings, the archive icon and current period identify the administrator policy. In Incidents, the review opens a separate screen with the case type, reference, closure clock, hold revision and eligibility. The approval dialog opens at its title so a mobile user can read the removal scope before reaching the unchecked consent. The receipt gives structural references for lookup from Settings after the case leaves the list. The interactive screens and the light reference use the same archive icon. [Dashboard workflow](160-investigation-retirement-dashboard.md)

## Historical baseline and mapping retention

The light device detail keeps its 36px archive icon and dependency information
in revision history. Eligible revisions offer an administrator a separate
confirmation with the revision, operation, policy version and deadline. The
dialog focuses the title, requires an unchecked consent control and returns
focus on cancel. After submission, the verified receipt receives focus. Each
receipt group is labelled for its revision. Reopening history retrieves the
recorded receipt from the server. [Dashboard workflow](197-configuration-retention-dashboard.md)


## Exact identity review reference

The identity dependency disclosure displays a fingerprint only for a complete
bounded review. Pending timing retains the ordinary dependency facts. An
oversized review displays the record-limit status. The client rejects a
fingerprint that contradicts the timing. [Checkpoint206](206-identity-retention-review-binding.md)

## Identity retention periods

Settings groups the two periods under one 40 px archive icon. Each period has
its own approved edit flow. The dependency disclosure shows the timing and
retained references together with the existing UTC time format. [Checkpoint205](205-identity-retention-periods.md)

## Identity dependency disclosures

Devices and Settings use the same labelled disclosure for the administrator's
identity dependency review. Open it by keyboard or touch. The panel shows the
current identity state and retained references with the existing 36 px archive
icon. A response outside the requested scope shows the normal retry state.
[Checkpoint204](204-identity-retention-review.md)

## Configuration removal and retained history

From the current configuration approval receipt, reveal the removal plan and
open a separate confirmation. The dialog focuses the heading and requires
unchecked consent. The verified receipt receives focus after completion.
Retained mapping and baseline rows show a 36px archive icon, their publication
header and an administrator receipt disclosure. Removed content is absent from
the retained row. [Dashboard workflow](202-configuration-erasure-dashboard.md)

## Dashboard revamp, passes 1-3

The workspace shell uses grouped navigation (MENU, GENERAL), a search-pill "Go to page" dialog that filters only the current role's destinations (navigation, not record search), and an Overview bento: four stat cards (hero: retained alerts), recent alert signals, visibility gaps, a sensor heartbeat card with a pause control, retained-event identity bars with a hidden data table, a contact-status semicircle gauge, open investigations and the metadata scope list. Every figure comes from existing summary, alerts and incidents reads. See `docs/claude-plans/ui-revamp.md` and `docs/c007-ui-revamp-passes-1-3.md`.
