# MediGuard end-to-end testing guide

[Quickstart](#quickstart) · [First investigation](#first-investigation) · [Disposable lab](#disposable-lab) · [Coverage matrix](#coverage-matrix) · [Browser walkthroughs](#browser-walkthroughs) · [Sensor and detections](#sensor-and-detections) · [Retention and recovery](#retention-and-recovery) · [Automated checks](#automated-checks) · [Evidence](#evidence-and-open-gates) · [Troubleshooting](#troubleshooting) · [Tester checklist](#tester-checklist)

## Quickstart

1. Open the running developer app at **http://127.0.0.1:3001** on this workstation. A fresh checkout defaults to port **3000**. Use the exact configured loopback origin. From the repository root, run `.venv/Scripts/python.exe scripts/doctor.py --services`. The API's `/health/live` and `/health/ready` on **http://127.0.0.1:8000** should return 200. API readiness checks database/schema access. Detection freshness also depends on the continuous worker.
2. Use the generated role-specific account in `data/generated/local-demo/credentials.json`. Enter the workspace, username and password in the **Workspace**, **Username** and **Password** fields, then choose **Sign in**. Use separate browser profiles for admin, analyst and viewer or sign out between roles. The sensor identity is for the machine client. Keep the private file, environment values, credentials, cookies, request headers and tokens out of reports, screenshots, traces and terminal output.
3. Start as viewer. In **Overview**, check the synthetic workspace, time window, inventory, contact/visibility and alert summaries. Open **Devices**, **Sensors**, **Alerts** and **Incidents**. As analyst, repeat with **Network events** available. As admin, inspect **Users**, **Audit** and **Settings**, including **Source retention** and **Browser session retention**, and close any review dialogs without approving changes. Use **Sign out** when finished.

Treat the running developer app as read-only for product testing. Perform state-changing investigations, configuration, enrollment, ingest/replay, retention, and fault/recovery exercises in a disposable lab. Use only repository-reviewed synthetic metadata. MediGuard is agentless. Contact records are not capture coverage, alerts are investigative signals, and missing visibility is a telemetry gap. Keep external AI disabled and egress inside its approved scope. The app must never offer device controls, inspect or store payloads, expose process-level telemetry or direct clinical device actions. [Scope](01-product-scope.md) · [Agentless ADR](adr/ADR-0001-agentless-network-monitoring.md) · [Synthetic-data ADR](adr/ADR-0006-synthetic-data-and-nonclinical-boundary.md)

## First investigation

1. As **analyst**, open **Alerts**. Select the network **Alert type**, then a seeded rule such as NET-001 or NET-003 if available. Choose **Apply alerts filters** and open a matching row. Read the rule/version, severity, evidence confidence and identity context separately. Follow **Original normalized records** for event evidence or **NET-003 event-time windows** for a failure snapshot. Check source and receive clocks where shown. Historical evidence should agree with the original mapping, approved policy, peer, port/transport and rule facts even after current configuration changes.
2. From **Related investigations**, open a linked incident when one exists. Review attached alerts, notes and activity. Return to **Network events** and filter by the available device or responder port. Open a matching **Normalized network event** and compare the source-time mapping, capture segment, recorded service and source/receive timing. A device drilldown under **Devices** also offers **Observed peer metadata** and **Review matching metadata**.
3. Switch to viewer. Repeat the alert and incident reads using their approved projections. **Network events** and human mutation controls should be absent. The event API should deny a viewer request. If network alerts or incidents are absent, record the actual empty state and repeat in the seeded isolated browser lab. The guide's [sensor and detections](#sensor-and-detections) section defines fixture-specific expectations.
4. In a **disposable lab** as analyst, continue with [Incidents and notes](#incidents-and-notes) to create, attach, assign, resolve and reopen a case. Verify the result as admin in **Audit**.

## Disposable lab

**Automated browser or API testing.** Use the separate PostgreSQL test service described under [Automated checks](#automated-checks). The browser harness creates a fresh random schema, private disposable accounts, reviewed synthetic scenarios and a short-lived API on a free loopback port. Its web service uses port **3100** and Chromium desktop/mobile projects. It cleans up its own schema and private delivery files. The stated journey commands run the scripted UI, including role sign-ins. Use `--headed` on a targeted command to watch a journey. Do not supply developer credentials, share traces, or start a second app run on the same port.

**Freely clicking through write workflows.** Use the normal bootstrap and startup commands below in a **fresh checkout on a separate disposable Windows VM or workstation** with Docker Desktop's Linux engine. This keeps the default database/API ports and private deliveries separate from the running developer app. Verify the lab owns its services and volumes before using them. Run the following from the lab repository root with the pinned Node 24.22.2, pnpm 10.33.4, uv 0.13.7 and Python 3.13.18. Compose pins PostgreSQL 18.7 by digest.

```powershell
python -m pip install --target .tools/uv uv==0.13.7
pnpm install --frozen-lockfile
.tools/uv/bin/uv.exe sync --locked --all-packages
.venv/Scripts/python.exe scripts/bootstrap_env.py
.venv/Scripts/python.exe scripts/mg.py infra-up
.venv/Scripts/python.exe scripts/mg.py db-migrate
.venv/Scripts/python.exe scripts/mg.py seed-demo
```

In three lab terminals run `.venv/Scripts/python.exe scripts/mg.py api`, `.venv/Scripts/python.exe scripts/mg.py worker-follow` and `.venv/Scripts/python.exe scripts/mg.py web`. Check `AI_ENABLED=false` privately and run the doctor. Use the lab's own private credential file at the same relative path. Seed creates three fictional profiles and policies and preserves operator changes on rerun. Apply migrations only to the intended database while its API and worker are stopped. When finished, stop the lab's foreground services with Ctrl+C and use `.venv/Scripts/python.exe scripts/mg.py infra-down` **in that lab** to stop its PostgreSQL service. The task preserves volumes. [Setup](05-environment-setup.md) · [Environment runbook](29-environment-verification.md) · [Seed](36-demo-seed.md)

## Coverage matrix

Availability in the table is based on the [full retained feature ledger](28-implementation-roadmap.md#full-retained-feature-ledger), [FR/NFR acceptance](02-requirements-and-acceptance.md), [issue backlog](22-issue-backlog.md) and current code. **Demo** means the local release surface can be inspected if suitable seed/history is present. **Lab** means use isolated synthetic services for mutation, fault injection or repeatable assertion. **Gated** means a partial executable surface exists or qualified infrastructure/authorization is needed. **Pending** means there is no end-to-end product path for the retained feature today.

| Priority and IDs | Feature, availability and test path |
| --- | --- |
| P0 FR-001/008/020, MG-014/022/023/051 | Three fictional profiles, inventory and static identity. **Demo/Lab**. All human roles inspect **Devices** and **Capture segments**. Admin registers, edits, archives and publishes scoped mappings. [Inventory and attribution](#inventory-and-attribution) |
| P0 FR-002/003/004/013/017, MG-024 through MG-026, MG-037/044/052 | Sensor registry, versioned credential issuance/rotate/revoke, heartbeat, declared scope and visibility episodes. **Demo/Lab**. All roles review summaries. Admin manages registry. Machine bearer authenticates sensor contact. [Sensor administration](#sensor-administration) · [Sensor and detections](#sensor-and-detections) |
| P0 FR-005/006/007, NFR-002/003, MG-030 through MG-037, MG-090 through MG-092 | Canonical reviewed fixture pipeline, replay, completion and outbox. **Lab** with sensor credential, worker and compiled-in fixture catalogue. Native header-only check is **Gated** by its pinned runtime. Live/PCAP producer, capture and payload-sentinel authorization remain gated. [Sensor and detections](#sensor-and-detections) |
| P0 FR-009 through FR-014, MG-040 through MG-047, MG-110 | Approved peer/service policies, NET-001/002/003, SYS-001 and original evidence integrity. **Demo/Lab**. Admin publishes. Analysts/admins inspect original event/window records. Viewers get selected incident/alert evidence. [Baselines](#baselines) · [Rule checks](#rule-checks) |
| P0 FR-014/015/017/020, NFR-006/007, MG-050 through MG-057, MG-094/096/106 | Overview, device/peer metadata, network events, alert/incident drilldown and app administration. **Demo/Lab**. [First investigation](#first-investigation) · [Browser walkthroughs](#browser-walkthroughs) |
| P0 FR-016/018, NFR-012, MG-054/062/094 | Manual/automatic investigations, notes, status, assignment, audit append and local verification. **Demo** for reads, **Lab** for writes and audit negatives. [Incidents and notes](#incidents-and-notes) · [Audit and settings](#audit-and-settings) |
| P0 FR-019, NFR-004/005/006, MG-020/021/060/061/094 | Admin/analyst/viewer access, session lifecycle, CSRF, paging, tenant and nested object authority. **Demo/Lab**. [Sign-in and user administration](#sign-in-and-user-administration) |
| P0 NFR-001/007/010, MG-001 through MG-005, MG-010 through MG-015, MG-063 through MG-065, MG-093/095/096/105 through MG-109/111 | Project setup, skills, schema/CI/contracts, browser accessibility, packaging, pin/scan/SBOM and release gates. **Lab/Gated**. Local app qualification is scoped. Fresh-machine/remote/independent gates and image failures remain open. [Automated checks](#automated-checks) · [Evidence](#evidence-and-open-gates) |
| P1 FR-021, MG-070 through MG-075 | Bounded evidence bundle and provider-free cited facts, hypotheses, checks and editable draft. **Demo/Lab** with allowed evidence and human approval. Live provider conformance and egress/retention approval **Gated**. [Investigation assistance](#investigation-assistance) |
| P1 FR-022, MG-080 | DNS enrichment, DNS rule and SNI where observable. **Pending/Gated**. No browser route. Before any L7 collection, obtain the new ADR and explicit authorization, then verify a field allowlist, privacy/retention and stable canonical ID with enrichment on/off. |
| P1 MG-081/098 | DHCP/ARP identity, ambiguity and identity-change signals. **Pending/Gated**. Requires an approved passive adapter. Future lab checks cover conflicting/expired leases, segment isolation, unresolved ambiguity and original source-time identity. [Static identity available now](#inventory-and-attribution) |
| P1 FR-023, MG-082 | Bounded selected event/incident CSV. **Demo** inspection, **Lab** download and audit. Analyst/admin only. [CSV and saved filters](#csv-and-saved-filters) |
| P1 MG-097 | Per-user event/alert/incident saved filters and richer notes. **Demo/Lab**. Roles follow the resource. Notes require investigation write authority. [CSV and saved filters](#csv-and-saved-filters) · [Incidents and notes](#incidents-and-notes) |
| P1 NFR-008, MG-093/098/099 | Additional volume/identity rules **Pending**. Extended observability and load/resilience **Lab/Gated**. Local outage, duplicate/restart and bounded capacity cases exist. Future rules need threshold/version, near-miss and ambiguous identity tests. [Rule checks](#rule-checks) · [Automated checks](#automated-checks) |
| P1 NFR-009/011, MG-066/067/093/099 | Source and browser-session retention policies, deletion, source fences, session receipts and audit. **Demo** read-only, **Lab** for approval, cleanup and restore. Later entity policies and managed/off-host recovery **Pending/Gated**. [Retention and recovery](#retention-and-recovery) |
| P2 MG-083/084 | OCSF/ECS adapters and approved fixture-only Elastic/SIEM delivery. **Lab/Gated**. No general stored application export or destination picker. [Adapters and approved SIEM fixture](#adapters-and-approved-siem-fixture) |
| P2 MG-085/100 | CMMS/biomed, NAC, DNS/DHCP and LLDP. **Pending/Gated**. Needs customer contracts and passive-data approval. Future lab tests cover exact mappings, missing fields, restricted destinations and tenant isolation. |
| P2 MG-089 | Managed multi-tenant onboarding/admin. **Pending**. Tenant and object isolation **Lab** now. Future test provisions and deprovisions a separate tenant and verifies operator isolation and audit throughout. |
| P2 MG-101 | Customer Linux appliance, packaging, HA and fleet. **Pending/Gated**. Needs capture approval, signed updates, capacity and DR evidence. Future test covers verified installation/update/rollback, failover and preserved data. |
| P2 MG-086/087/102 | Enterprise SSO/MFA, customer PKI/mTLS and managed secrets. **Pending/Gated**. Current role sign-in and local bearer lifecycle have lab tests. Future enterprise acceptance covers enrollment, revocation, rotation, expiry, emergency access and recovery. |
| P2 MG-088 | WORM and external audit anchoring. **Pending/Gated**. Local verification exists. Future trusted independent anchor must expose history rewrites and survive loss of the application database. |
| P2 MG-102/103 | Formal incident response, support/vulnerability handling and DR. **Pending/Gated**. Local owned restore rehearsal exists. Future acceptance requires named owners, support policy and exercised RPO/RTO. |
| P2 MG-104 | Regulatory impact, QMS and independent conformity. **Gated**. Qualified intended-use/jurisdiction review and independent assessment are the acceptance route. No app action or local suite establishes conformity. |
| OD-005, MG-104 separate conditional track | Optional QNX lab traffic source and future device-side/vendor integration. **Gated**. Fixtures exercise the app without QNX. Device-side work requires explicit new approval, ADR and safety/change-control review. No current QNX agent or hardware acceptance test. |

## Browser walkthroughs

### Sign-in and user administration

- **All human roles.** Sign in, refresh, navigate, then sign out. Sign-in restores the current role. Sign-out returns to the sign-in screen and old protected views are cleared. In the lab, test a wrong password and session revocation from another browser context. A failed restore should offer an explicit retry or fresh sign-in when applicable. Under rate limiting, wait for the server-provided retry window.
- **Admin, lab.** Go to **Users → Create workspace user**. Choose a fictional username/display name, a private initial password and **Workspace role**. Choose **Review user change**, confirm and approve. Open **Review user …**, use **Change user access** to change role or active state, then **Revoke user sessions**. Verify role-dependent navigation and revoked/deactivated-session behavior from the other profile. Use a disposable secondary account for self-authority and stale-write tests. An analyst or viewer should see no **Users** entry and receive denial from the corresponding API. Initial passwords do not reappear in details or audit.
- **Lab automated boundaries.** Exercise expired and missing sessions, CSRF, wrong roles, tenant ownership and nested foreign-parent references using the auth/resource suites. Cross-tenant detail or cursor substitution must not produce another tenant's data. A conflict or uncertain write calls for **Refresh and review** before a fresh approval.

### Inventory and attribution

- **All human roles.** **Devices → Review DEV-PM-01** (or another seeded device). Inspect configured inventory, baseline context and peer metadata. Go to **Capture segments** and open a segment to compare configured scope with observed evidence. Test paging and empty state. Viewer sees selected evidence; analyst/admin can follow an authorized metadata drilldown.
- **Admin, lab.** **Devices → Register device**. Enter a unique fictional reference and name, choose a lab capture segment and **Save inventory**. Open it, use **Edit inventory** and finally **Archive record**. Verify readback and that existing evidence remains readable. Try a duplicate or invalid field. Analyst/viewer should have no inventory write controls.
- **Admin, lab.** **Capture segments → Create capture segment → Review capture segment → Approve capture segment**. On a device open **Static identity configuration → Create static mapping**, select the synthetic IP, scope and confidence, then review and approve. Use **Draft mapping revision → Review mapping approval → Approve mapping revision** for an effective change or retirement. Compare events before/after the revision and different scopes. Unknown or ambiguous identity remains unresolved; no cross-segment attribution. Competing edits require a fresh review, and archived parents cannot receive new mappings. [Historical identity](34-inventory-and-static-identity.md) · [Record-time ADR](adr/ADR-0031-server-record-time-for-static-mappings.md)

### Sensor administration

- **All human roles.** **Sensors → Review sensor …**. Compare declared mode/scope, last contact and **Reported sensor diagnostics**. Unknown counters and fixture capture state must remain honest. Stale contact can coexist with unknown coverage.
- **Admin, lab.** **Sensors → Register sensor**. Choose a lab segment and fixture mode, then **Review sensor administration** and approve. If testing one-time delivery, reveal in private, dismiss with **Discard credential view**, refresh and confirm it cannot be retrieved again. On a disposable sensor use **Rotate sensor credential** and approve, then revoke via the sensor detail. The machine integration cases verify old, rotated and revoked token behavior and prevent another tenant's scope. No raw token should appear in registry reads or audit. Analyst/viewer cannot administer sensors. For a lost response inspect the registry and review any deliberate new rotation. [Sensor boundary](35-sensor-credentials-and-heartbeat.md) · [Browser one-time delivery](56-sensor-administration-workspace.md)

### Baselines

- **All human roles.** **Baselines** or **Devices → Review baseline in this segment**. Choose a device and capture scope; read approved peers/services, current context and paged immutable history. Check service, port and transport as separate fields. Actual service may be unknown.
- **Admin, lab.** Choose **Draft baseline approval**. Use **Add approved peer** or **Add service tuple**, enter rationale and review the entire publication, then **Approve publication**. Compare immediate and scheduled UTC revisions or retirement using **Publication state** and revision history. New eligible evidence should use the effective policy. Old alerts keep the original approval and evidence. Review validation for duplicates, invalid scope and stale competing drafts. Analyst/viewer can inspect approved context without publishing. [Baseline workflow](54-baseline-approval-workspace.md)

### Incidents and notes

- **Analyst/admin, lab.** **Incidents → Create manual investigation**. Enter a fictional **Investigation title** and **Human investigation summary**, review the human action and save. Open the case and use **Attach alert** to select synthetic evidence. Use **Change assignee** to select an eligible workspace user, then **Mark under review**, **Resolve investigation** with a reason and **Reopen investigation** explicitly. Check related case links from the alert, current assignee, status, history and corresponding audit actions. Test a stale version, duplicate attachment or invalid state transition through the isolated suite. Refresh after a conflict. Use **Retry original action** only when the app offers the exact reviewed retry.
- **Analyst/admin, lab.** On an incident select **Add note**, enter **Investigation note** and choose **Note format**. Plain text displays its characters literally. For Markdown use a harmless heading or emphasis, **Review note**, inspect **Note preview** and the source, then **Save reviewed note**. Confirm the immutable note and history after reload. The lab suite covers unsafe formatting boundaries and delayed/lost acknowledgement. Viewer can inspect permitted incident records and notes with no human mutation controls. [Human workflow](51-human-investigation-workflow.md) · [Notes](100-safe-formatted-note-ui.md)

### CSV and saved filters

- **Analyst/admin, lab.** Open **Network events** or **Incidents**, apply filters, then select individual rows or **Select all rows on this page** in **Selected metadata CSV**. Use **Download selected CSV**. Verify the actual file matches selected authorized rows, with bounded columns and spreadsheet-safe text. Open as text when checking formula-like synthetic values. Audit should record the bounded export. Viewer cannot export. Check empty selection, overflow, page/filter changes, session loss and cancelled or failed preparation with the browser and API tests.
- **Authorized reader, lab.** At **Alerts**, **Incidents** or **Network events**, change supported predicates and apply them. Under **Saved filters**, choose **Save as new filter**, enter a fictional name, reload, select it and **Apply saved filter**. Then test **Replace saved filter** and **Delete saved filter** with review. The same owner should recover the exact predicates. A separate account cannot see/use the preference. Viewer is limited to resources it may read. Stale/uncertain changes require a refresh and fresh review. [CSV](96-selected-metadata-csv-ui.md) · [Saved filters](98-private-saved-filter-ui.md)

### Investigation assistance

- **All human roles with evidence access.** In an eligible alert or incident inspect the authorized evidence and source citations. The local typed evidence bundle is also exercised via the API tests. Source limits and field allowlists apply to the selected record kind.
- **Analyst/admin, lab.** On an incident open **Investigation assistance → Prepare investigation draft**. Inspect the prepared explanation and retained citations. Choose **Review and edit as note**, edit the draft in the ordinary note workflow, review and explicitly save. Verify no note or status change was made before human save. Cancel a pending preparation and check for stale authority or lost source evidence. Viewer cannot prepare a draft. Output should distinguish observed facts from hypotheses and checks and avoid control/clinical instructions. Local deterministic output and isolated mock-provider tests cover failure and rejected claims. Do not enable AI or attach a real key for this exercise. [Bundle](104-local-evidence-bundle.md) · [Assistance UI](109-assistance-review-ui.md) · [Provider boundary](adr/ADR-0008-ai-external-egress-disabled-by-default.md)

### Audit and settings

- **Admin.** **Audit → Audit history**, apply an action/resource/time filter, open **Review audit sequence …**, and inspect exact sequence, actor/action, redacted metadata and recorded time. Under **Local audit verification** choose **Run local chain check**. Expect a verified result at its reported head, or a truthful incomplete/inconsistent/unavailable state. In the lab, compare against a known mutation and run the tamper/bounded checks. Privileged rewrite detection requires the separate external anchoring commitment. Analyst/viewer have no **Audit** navigation or API authority.
- **Admin.** **Settings** shows inherited/configured workspace label provenance and **Read-only application boundaries**. In the lab only, **Edit workspace label → Review label change → Approve workspace label**. Refresh and sign in as another role to verify the minimal header label changes without administrative metadata. Test stale review, rejection and reset to inherited. Analyst/viewer do not receive full settings authority. Treat **Source retention** as its own operational policy and follow the lab-only workflow below. [Audit](59-audit-workspace.md) · [Settings](61-workspace-settings-ui.md)

## Sensor and detections

### Reviewed ingestion and replay

In the disposable lab, start the API and continuous worker, verify readiness and use the built-in fixture forwarder from the repo root. It uses the lab's privately seeded sensor credential, reviewed fixture catalogue and its private durable checkpoint. Use the default simulation identity to test deduplication. A fresh simulation UUID represents an intentional independent source and is useful only when the case specifically needs one.

```powershell
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-normal
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-new-peer
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-new-port
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-failures
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-failures
```

- **Machine path.** The sensor authenticates heartbeat and the source catalogue through `POST /api/v1/sensor/heartbeat` and `GET /api/v1/sensor/source-inputs`. The client registers with `POST /api/v1/sensor/source-sessions`, submits reviewed rows to `POST /api/v1/ingest/zeek/connections`, then completes the same source. The server derives tenant and sensor from the bearer and verifies source pins, exact indexed outcomes and completion. Check forwarder summaries, one logical event per reviewed record and stable alert counts after same-identity replay. A completed local checkpoint may short-circuit a repeat CLI invocation. The TCP and ingest suites force actual retry/replay on the server and assert durable rows and acknowledgements.
- **Browser path.** As analyst/admin, open **Network events**, filter by device/transport/port as applicable and open a row. Compare source and receive clocks, segment/sensor attribution and historically resolved identity. As any human reader, view permitted alert evidence and **Sensors** diagnostics after the run. A refused, stale or failed sensor conveys a visibility gap or partial view. Fixture mode reports capture as not applicable and leaves unmeasured diagnostics unknown.
- **Failure checks, owned tests.** Exercise missing/revoked/foreign bearer, forbidden source/mode, malformed and oversized metadata, wrong digest, duplicate or conflicting batch identity, out-of-order clocks, worker restart, partial line, rotated file, unknown ACK and disk-full. Expected results include safe denial, exact durable ACK or bounded retry/quarantine and no unacknowledged advancement; inspect sanitized fixed codes. Completion needs full reviewed coverage and a matching final watermark. If the operator restarts after a transient failure, use the original source/checkpoint. An expired source halts without resurrection. The header-only Zeek check is separate. [Source registration](40-reviewed-source-sessions.md) · [Ingestion](42-durable-metadata-ingestion.md) · [Completion](43-source-completion-watermarks.md) · [Forwarder](44-reviewed-forwarder.md)

### Rule checks

Use the seeded policy and original mapping in a clean lab. The expected results below are per source/evidence, so apply filters before counting if the workspace also has unrelated alerts. Browse **Alerts** by **Alert type** and **Rule**. Analysts/admins can inspect full source facts; viewers see selected witnesses. A fixture count and a correlated alert count measure different things.

| Rule or case | Exercise and expected evidence |
| --- | --- |
| Healthy control | Run `metadata-v1-normal`. Approved peer and service metadata should appear with no new network violation for those records. An independent SYS-001 can still occur. |
| FR-010 NET-001 | Run `metadata-v1-new-peer` or the scripted `peer-edges` scenario. Confirm the original source/device scope, unapproved peer, and original baseline/version. Use the original event and check the peer edge and unresolved-origin negatives separately. |
| FR-011 NET-002 | Run `metadata-v1-new-port` against the seeded approved peer and baseline. Confirm the observed responder port/transport and original allowed policy. Service remains nullable. Check an approved tuple as the near miss. |
| FR-012 NET-003 | Run `metadata-v1-failures`. Verify the event-time interval, actual failed TCP facts, exact count/threshold and ordered referenced witnesses. In integration, run the window-edge, failure-near-miss, tie and bucket-boundary scenarios and duplicate replay. A near miss or ineligible record must not inflate the original threshold result. |
| FR-013 SYS-001 | Use the controlled clock in `test_sensor_gaps.py` for missed heartbeat, late/repeated contact, worker restart and recovery. In an owned interactive lab compare **Sensors** and visibility-type alerts after more than 180 seconds without accepted contact, allowing for the worker sweep. Run the fixture forwarder again for fresh contact. Expect one durable episode per gap, preserved history and recovered current contact. Always report this as lost visibility. |
| FR-008/009/014 history | Use unknown-origin and baseline-change fixtures with the identity/baseline integration tests. Missing or ambiguous identity remains unresolved. An eligible later connection can use a newly effective approval while older alert evidence retains its original facts. Tests reject contradictory positive evidence and verify grouping, outbox recovery and tenant separation. |

[Scenario catalogue](09-simulator-scenarios.md) · [Network rules](45-durable-network-evaluation.md) · [Time windows](46-net003-event-time-windows.md) · [Sensor visibility](47-durable-sensor-visibility.md) · [Positive-evidence integrity](103-positive-evidence-integrity.md)

## Retention and recovery

### Source retention

1. **Admin, demo inspection.** Go to **Settings → Source retention**. Check the displayed enabled/disabled policy, period and version. The recorded developer promotion left it unconfigured, version 0. Inspect **Synthetic source review** and **Source eligibility** without approving. Analyst/viewer cannot access the settings routes.
2. **Admin, disposable only.** Run the retention browser command below for exact aged and failed candidates. For freeform UI testing a disposable source must actually be old enough under server UTC, completed, fully evaluated and unpinned by retained evidence. A fresh interactive seed alone cannot make such a candidate. **Edit retention policy** → **Enable completed-source retention** → enter **Retention period in days** and **Approval rationale** → **Review policy change** → confirm and **Approve retention policy**. This establishes policy. A separately approved eligible source is required to start deletion.
3. In **Synthetic sources**, choose **Review source …** and inspect blockers. A source with retained evidence must stay protected. For an eligible synthetic source choose **Review source cleanup**. Review permanent expiry and approve with **Approve cleanup**. Check the run reference and status. The fence takes effect with approval, before worker deletion. In the isolated API/worker suite, verify hidden/expired normal reads and exports, blocked new machine submissions/replay, bounded progress and audit, and preservation of pinned evidence and other-tenant data.
4. For stale or lost approval, use **Refresh and review** to reconcile the exact original source/run before taking further action. For an owned failed run choose **View retention run … → Review retry → Retry cleanup** with confirmation. Verify the same fence and run, preserved progress and version-checked resumption. The browser harness drives browser review and schedules the authorized run. Separate integration/restore cases exercise worker completion, rollback and partial purge. Disabling policy cannot reverse an approved fence. [Retention UI](123-retention-settings.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md) · [Lifecycle plan](mg066-retention-plan.md)

### Browser session retention

1. **Admin, demo inspection.** Open **Settings → Browser session retention**. The developer cutover left the period disabled, with no eligible batch or cleanup receipt. Inspect the policy editor and close it without approving. The analyst and viewer lack administrator Settings authority.
2. **Admin, disposable only.** Use the retention browser command below for synthetic sessions old enough for removal. Open **Edit browser-session policy**, enable expired browser-session retention, enter the period and rationale, and review and approve the policy. The completed-source period stays the same. Both periods share a policy revision.
3. Review the server cutoff and eligible count, then choose **Review session cleanup**. Note the approval reference and confirm permanent removal. The receipt shows the actual cutoff and removal count, bounded to 100 sessions. Check that the current login and login audit history still work.
4. If a response is lost, use **Refresh and review** to check the original approval reference. A deliberate retry uses the same reference and version. After a full reload, use **Find a cleanup receipt** and that reference. Try the wrong role, stale policy, and duplicate approval in the isolated suite. [Browser workflow](130-browser-session-retention-settings.md) · [Developer promotion](133-browser-session-retention-local-promotion.md)


### Recovery rehearsal

Use owned synthetic clones and adapt the private archive procedure in the [backup and restore runbook](63-local-backup-and-restore.md) to the disposable source and current schema 0023. Keep each reference/candidate offline from app writers, restore separately, check schema, exact rows, audit and role authority, and exercise a corrupted archive and failed restore. Verify a post-approval partial purge resumes the same authorized run after restoration. An older snapshot can pass database integrity checks while missing a retention fence or a browser-session cleanup receipt. Compare to a trusted current reference or separately authenticated captured record before any cutover. Follow the runbook for supplying loopback DSNs and a private record path through the operator environment without revealing values.

```powershell
.venv/Scripts/python.exe -m scripts.check_retention_recovery
.venv/Scripts/python.exe -m scripts.check_retention_recovery capture-record
.venv/Scripts/python.exe -m scripts.check_retention_recovery check-record
```

The first command uses `MEDIGUARD_RECOVERY_REFERENCE_URL` and `MEDIGUARD_RECOVERY_CANDIDATE_URL`. Capture uses the reference URL and `MEDIGUARD_RECOVERY_RECORD_PATH`. Checking against a file uses the candidate URL, record path and `MEDIGUARD_RECOVERY_RECORD_SHA256` from an independently trusted handoff. Expect a missing or altered fence or session receipt, or an incorrect fingerprint, to fail closed. A valid version 2 record verifies the captured source fences and session receipts with unchanged rows. Use the WAL rehearsal when a required approval postdates the base backup. Managed custody, off-host restore and later entity policies remain open. [Session receipt recovery](131-browser-session-receipt-recovery.md) [Deployment rehearsal](124-source-retention-deployment-rehearsal.md) · [Coverage](126-retention-recovery-coverage.md) · [Portable record](127-retention-recovery-record.md)

### Adapters and approved SIEM fixture

**MG-083.** There is no adapter screen. Run `.venv/Scripts/python.exe -m pytest apps/api/tests/adapters/test_metadata_adapter.py` in the locked workspace. Compare the allowlisted facts, time representation and deterministic output to the pinned OCSF 1.6.0 and ECS 9.2.0 contract/schema tests. Bad metadata must fail without disclosure. [Local adapter](105-ocsf-ecs-integration.md)

**MG-084.** In an authorized isolated environment with the pinned TLS-enabled receiver and private provisioned CA/key, follow the [local receiver runbook](112-local-siem-receiver.md#local-operation). From that runbook use `uv run --locked --offline --all-packages python -m scripts.siem_demo --private-dir <approved-private-directory> --authorize-local-synthetic`, replacing the directory placeholder privately. The only approved route here is the fixed HTTPS loopback receiver for the packaged fixture. Verify first create (201), exact readback, duplicate create (409) reconciled as an existing exact document, one indexed document, and bounded private receipts. The tests cover wrong CA, denied keys and invalid input disclosure. Run local sender policy/fixture tests with `.venv/Scripts/python.exe -m pytest tests/siem` without a receiver. General stored application-data delivery, broader destination approvals and downstream acceptance are open. The receiver image security gate failed. [Delivery evidence](114-siem-cli-disclosure-boundary.md) · [Application export proposal](mg084-application-export-plan.md)

## Automated checks

Run from the repository root with the [pinned, locked stack](#disposable-lab). Use a shell that can access the installed tools and private test configuration. Start the separate Compose test DB only if needed, using `.venv/Scripts/python.exe scripts/mg.py infra-test-up`. It targets the loopback test service on **55432**, with database and user both `mediguard_test`. Use the ignored test configuration without printing its contents. The developer PostgreSQL port is **5432**. The ordinary `scripts/mg.py test` path may skip PostgreSQL without test configuration. For acceptance use the required gate. Stop the test service only when you own it and no other run needs it.

| Check | Supported command and expected evidence |
| --- | --- |
| Live readiness | `.venv/Scripts/python.exe scripts/doctor.py --services`. Reports tool/lock/Compose and live/ready/web checks. Use before starting duplicate services. |
| Fast backend checks | `.venv/Scripts/python.exe -m pytest apps/api/tests apps/forwarder/tests packages/contracts/tests`. Uses the locked test dependencies. Covers contracts, configured boundaries, normalization, rules and forwarder behavior without substituting for the required PostgreSQL gate. |
| Complete functional backend | `.venv/Scripts/python.exe scripts/mg.py test-db`. Requires isolated test DB. Includes migration/schema, API/DB, auth/tenant, detection/forwarder, audit, export and read/workflow assertions. Fault cases that control owned containers also require Docker and the exact pinned image. Capacity-marked tests are separate. |
| Browser install | `pnpm exec playwright install chromium`. Required once per pinned Playwright install. |
| Reference and browser transport | `pnpm test:ui` or `.venv/Scripts/python.exe scripts/mg.py test-e2e`. Uses port 3000. Use a free port 3000 in a disposable checkout/host so Playwright cannot reuse an unrelated service. This gate covers the prototype and API transport, including Axe checks where defined. Failure traces stay private. |
| Full application browser | `pnpm test:app`. Requires test DB, Chromium and a free port 3100. Uses actual APIs and disposable PostgreSQL with desktop/mobile roles, reviewed scenarios and scoped Axe checks. Verify terminal counts and owned cleanup. Run the extra retention command below as well to exercise the specially aged candidates. |
| Client and contracts | `pnpm test:client` and `pnpm api:check`. Runtime/intent checks, compile-time negative cases and generated OpenAPI/browser drift check. |
| Static quality and build | `.venv/Scripts/python.exe scripts/mg.py lint`, `pnpm format:check`, `pnpm build`. Reports Python lint/format/types, web lint/types/format and production compilation with contract drift check. Run the build away from the live web process's build output. |
| Detection, ingestion and scoped recovery | Use the targeted commands below. PostgreSQL required. Count passes, failures, skips and final cleanup. |
| Real API/worker/DB recovery | Use the targeted process and database commands below. Database outage tests require host Docker and the pinned PostgreSQL image. They create/fault only owned containers; expect zero partial admission and original-batch recovery. [Process recovery](70-api-worker-process-recovery.md) · [Database recovery](74-inflight-postgresql-recovery.md) · [Prolonged outage](101-prolonged-postgresql-outage.md) |
| Capacity and real disk full | Use the exact [owned-DB capacity recipe](65-synthetic-pipeline-capacity.md#repeat-the-qualified-profile-from-windows) and `infra/docker/capacity.Dockerfile`. It uses the pinned Linux image and bounded 4 MiB spool tmpfs. Expect two 1,000-record scenarios with no loss and duplicate replay, at least 20 records/s and at most 5 s maximum conservative post-commit alert latency; record environment and latency distribution. Expect two separate disk-full/recovery cases. Avoid concurrent heavy runs. |
| Zeek native header-only | `.venv/Scripts/python.exe scripts/mg.py zeek-verify`. Requires approved pinned image and Docker. Verifies fixed header-only synthetic input and metadata parity. `zeek-replay` is an alias for this check. |
| Secret/dependency scans | Use the commands below. Run the full source scanner in Linux CI or an equivalent compatible checkout if Windows reports WinError 206 from the scanner's argument list. Dependency advisory services require connectivity. Review any findings, and keep reports private when they contain environment details. |
| Image scan/SBOM and release | Follow [quality gates](26-ci-cd-and-quality-gates.md), [runtime SBOM checkpoint](94-reviewed-runtime-input-sbom.md), [PostgreSQL assessment](102-postgresql-security-update.md) and [SIEM image assessment](112-local-siem-receiver.md#final-imagesecurity-assessment-and-remaining-gate). Bind scan database, exact image digest and SBOM to the build and retain failure evidence. |

Targeted commands use the same separate test DB as the required backend gate. The browser scenario commands share port 3100, so run them in sequence. Specs under `tests/app` are the exact UI sequences for the covered features. Select any spec with the same harness entry point.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/analyst.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/inventory.spec.ts tests/app/identity.spec.ts tests/app/sensors.spec.ts tests/app/baselines.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/users.spec.ts tests/app/session-visibility.spec.ts tests/app/audit.spec.ts tests/app/settings.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/csv.spec.ts tests/app/saved-filters.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_app_scenarios.py tests/integration/test_forwarder_tcp.py tests/integration/test_detection_worker.py tests/integration/test_failure_windows.py tests/integration/test_sensor_gaps.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_auth_boundaries.py tests/integration/test_investigation_workflow.py tests/integration/test_evidence_bundle.py tests/integration/test_assistance_api.py tests/integration/test_exports.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_retention_api.py tests/integration/test_retention_purge.py tests/integration/test_session_retention.py tests/integration/test_retention_recovery.py tests/test_retention_recovery_cli.py tests/test_retention_recovery_record.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_process_recovery.py tests/integration/test_database_recovery.py
```

```powershell
New-Item -ItemType Directory -Force artifacts | Out-Null
.tools/uv/bin/uv.exe run --locked python scripts/check_secrets.py
.tools/uv/bin/uv.exe export --locked --all-packages --no-emit-workspace --format requirements-txt --output-file artifacts/python-requirements.txt
.tools/uv/bin/uv.exe run --locked pip-audit --no-deps --disable-pip --require-hashes -r artifacts/python-requirements.txt
pnpm audit --audit-level=high
```

## Evidence and open gates

Guide verification on **18 November 2026**, against application source at `09dd297` before the documentation change. Developer health endpoints and web returned HTTP 200. The service doctor passed all 13 checks. `pnpm test:client` passed 342 tests with zero failures/skips; both contract checks passed with 76 browser operations. The pnpm shim printed an engine warning for its Node 22 process. The doctor passed the project's Node check. The focused PostgreSQL recovery/CLI/record selection passed 22 tests. The isolated retention browser run passed 8 desktop/mobile cases, admitted 15 fixture events, handled 15 duplicates and completed 6 reviewed sources. Its cleanup reported success.

The isolated analyst selection passed 10 desktop/mobile cases covering viewer evidence, manual investigation, formatted notes, local assistance and keyboard/Axe checks. A transient mobile proxy `EADDRINUSE` diagnostic appeared while the suite was running. The assertions passed without retry and owned cleanup completed. Broader host availability remains tracked under MG-099. The full Windows secret scanner hit the process argument-length limit (WinError 206).

[Checkpoint133](133-browser-session-retention-local-promotion.md) records the subsequent schema 0023 promotion. The live API, worker and dashboard passed 13 readiness checks. Desktop and mobile verified disabled session cleanup, viewer denial, keyboard focus and zero Axe violations. The disposable browser and PostgreSQL evidence covers policy changes, cleanup and restore at [checkpoint130](130-browser-session-retention-settings.md) and [checkpoint131](131-browser-session-receipt-recovery.md).

Older acceptance is useful evidence at the linked checkpoint:

- [Checkpoint 117](117-source-expiry-machine-guards.md) records 1,946 passing native functional cases on the earlier main source, with four capacity cases deselected. [Checkpoint 125](125-source-retention-local-promotion.md) records developer schema 0022, an exact owned restore of 52 tables and 538 rows, a default-disabled administrator view, viewer denial and the final developer readiness checks. This guide did not change the developer retention policy or inspect private credentials.
- [Checkpoint 127](127-retention-recovery-record.md) records 30 passing scoped native cases and a separate physical-archive replay using the portable record. [Checkpoint 102](102-postgresql-security-update.md) records a passing isolated 21-case resource gate and a prior shared capacity failure. [Checkpoint 101](101-prolonged-postgresql-outage.md) records eight owned DB outage cases. Broader MG-099 qualification remains open.
- [Checkpoint 109](109-assistance-review-ui.md) records the staged assistance/browser acceptance and scoped corrections. Provider review and live conformance are pending MG-075. [Checkpoint 105](105-ocsf-ecs-integration.md) records local adapter tests. [Checkpoint 112](112-local-siem-receiver.md) records successful approved fixture delivery and a failed receiver image gate with 16 HIGH/12 MEDIUM findings. [Checkpoint 113](113-siem-guava-remediation-candidate.md) records a rejected library replacement. MG-084 general application delivery and MG-111 remediation remain open.
- **Failed/open release gates.** Zeek MG-107 and PostgreSQL MG-109 still have recorded image findings. [Header-only Zeek evidence](41-zeek-header-verification.md) is scoped. The payload-sentinel request was rejected by automatic approval review and was never run. Live/PCAP readiness remains gated. Fresh-machine/remote CI, independent release and full retained P1/P2 acceptance remain unverified. [Implementation state](implementation-state.md) · [Release criteria](17-deployment-and-release.md)

## Troubleshooting

| Symptom | Check and expected recovery |
| --- | --- |
| Browser unavailable or wrong page | Check the recorded configured loopback origin and doctor. Confirm which process owns the port privately. Preserve existing listeners. The API root may return 404; use the health paths. |
| API live but ready fails | Check the intended PostgreSQL service, explicit migration/schema and local API configuration. Restart or migrate only the disposable lab unless coordinating a separate developer maintenance window. |
| No alerts or events | Seed supplies configuration; it creates no traffic. In a disposable lab run the reviewed fixtures and the continuous worker. Clear filters and confirm source time, baseline and mapping. Viewer must use approved alert/incident evidence. |
| Stale sensor, missing counters or mismatched timestamps | Inspect contact, declared capture scope and measured diagnostics separately. Use the owned synthetic schedule for predictable overdue/recovery. Inspect source time and server observation clocks separately. |
| 401/403/404/409/429 or uncertain approval | Confirm current session and role, expected tenant/scope, current version and server retry interval. Cross-tenant resources must remain inaccessible. Refresh and review uncertain writes. Retry the exact original only where supported. |
| Replay appears idle | The original local checkpoint may already be complete. Verify source/receipt counts and run the isolated TCP replay checks. A separate simulation identity represents new synthetic work. |
| Retention source is blocked or run is waiting | Inspect displayed age, completion, evidence pin, policy and status. Use the prepared retention lab for aged/failed cases. Browser approval alone does not demonstrate worker deletion. |
| Test harness cannot connect/start | Verify the separate PostgreSQL service and test authority, pinned Python/pnpm/Chromium and free port 3100. A restricted shell may lack tool or ACL access even when HTTP is healthy. Compose/test ports must refer to owned services. Never print secrets or change private permissions to work around a denial. |

## Tester checklist

- [ ] Record Git revision, date, runtime, suite counts and any skips/failures. Use only reviewed synthetic metadata and keep external AI disabled.
- [ ] Check developer readiness and read-only Overview drilldowns as viewer, analyst and administrator.
- [ ] Confirm viewer restrictions and session recovery. In the lab, create/change a user and revoke sessions. Run cross-tenant, nested-role and CSRF tests.
- [ ] In the lab, register/archive inventory, publish/retire a scoped mapping, publish a new baseline and compare original evidence with current policy.
- [ ] In the lab, register/rotate/revoke a sensor and verify heartbeat/visibility semantics without exposing the one-time credential.
- [ ] Ingest reviewed normal and anomaly fixtures, check time/identity, replay without duplicate logical results and verify all four rule paths and near misses.
- [ ] In the lab, create/attach/assign/resolve/reopen an investigation, save plain and reviewed Markdown notes and explicitly save an edited local assistance draft.
- [ ] In the lab, download a selected CSV, apply and delete a private saved filter, review audit and verify settings propagation and denials.
- [ ] In the lab, verify retention eligibility, permanent fence, retry, deletion, and restore coverage. Check browser-session cleanup receipts and lost-response reconciliation in the lab. Inspect both policies without editing them on the running demo.
- [ ] Run the applicable automated gates and record the release/approval gaps in this guide. Retain sanitized evidence and clean up only the owned lab.
