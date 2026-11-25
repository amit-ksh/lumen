# MediGuard end-to-end testing guide

[Checkpoint173](173-approved-demo-service-recovery.md) restores the existing approved developer services at 73d00b4/schema 0030. All thirteen readiness checks and eighteen desktop/mobile investigation views pass. For read-only testing of both device profiles with the same accounts, leave a normal minute between profiles so the existing read budgets apply. An HTTP 429 requires waiting for the reported window and an explicit retry. No budget reset or limit increase is part of testing.

[Revisions and environments](#revisions-and-environments) · [Quickstart](#quickstart) · [Windows setup](#windows-setup) · [First investigation](#first-investigation) · [Disposable lab](#disposable-lab) · [Coverage matrix](#coverage-matrix) · [Browser walkthroughs](#browser-walkthroughs) · [Sensor and detections](#sensor-and-detections) · [API checks](#api-checks) · [Retention and recovery](#retention-and-recovery) · [Automated checks](#automated-checks) · [Evidence](#evidence-and-open-gates) · [Troubleshooting](#troubleshooting) · [Tester checklist](#tester-checklist)

## Revisions and environments

| Where | Git revision and schema | Use it for |
| --- | --- | --- |
| Main checkout and disposable lab | `33b50b4`, `0030_investigation_erasure`. Subsequent documentation commits record live verification. | Inspect the running developer demo. Run writes, failure injection and restores against owned synthetic lab resources. [Promotion record](164-investigation-retirement-local-promotion.md) |
| Investigation retirement lab | `codex/mg066-retention`, checkpoint 162, `0030_investigation_erasure`. | Exercise the administrator dashboard, durable receipt lookup and exact restore checks on disposable PostgreSQL schemas. [Browser workflow](160-investigation-retirement-dashboard.md) [Approval tests](159-investigation-retirement-api.md) · [Recovery tests](158-investigation-retirement-recovery.md) |
| Volume rule lab | `codex/mg098-volume`, schema `0032_connection_volume_rule`. | Exercise exact baseline approval, deterministic NET-004, original evidence/filters, local assistance, ordinary forwarding and protected restore/upgrade checks in disposable labs. Shared promotion remains pending. [Upgrade evidence](172-volume-upgrade-rehearsal.md) [Implementation plan](mg098-connection-volume-plan.md) |
| SIEM application-export proposal | `codex/mg084-export-plan` at `0e84539cced6ead729a8bf19bf78603265e27996`, `0020_note_formats`. | Review the proposed authorization and delivery tests. The fixture-only sender is the runnable path on main. [Proposal](mg084-application-export-plan.md) |
| Approved external or equipment lab | Record the exact Git revision, Alembic schema, pinned receiver or runtime, equipment and approval in that run's evidence. | Live AI, destination acceptance, capture and optional QNX equipment, and other gated roadmap items. |

From the checkout under test, record `git rev-parse HEAD` and `.venv/Scripts/python.exe -m alembic -c apps/api/alembic.ini heads`. The second command reports the checkout's migration head. API readiness checks the running database against the API's expected schema. Record the actual deployment revision and schema separately when testing a service started from another checkout.

The isolated `codex/mg098-volume` branch adds NET-004 on schema 0032 in [checkpoint166](166-connection-volume-runtime.md). Its PostgreSQL tests publish an exact limit, ingest the reviewed `metadata-v1-volume` fixture and run the worker. A limit of 500 produces two matches from six original-policy tasks; missing counters are unavailable evidence and the unknown origin gets no volume task. Administrator and analyst reads include exact counters, while viewers retain bounded provenance. The baseline dashboard field is in [checkpoint167](167-baseline-volume-dashboard.md). On the isolated branch, draft an administrator approval with `9007199254740993`, verify the exact review and readback, copy it through another publication, then clear it explicitly and inspect the original history. Original volume evidence and rule filters are in [checkpoint168](168-original-volume-evidence-dashboard.md). Local assistance, ordinary forwarder, encrypted logical restore and combined upgrade/rollback acceptance are recorded in checkpoints169 through172. Protected shared promotion remains pending. Do not use this branch's newer migrations against the shared demo as part of this guide.

## Quickstart

The workflow below takes you through the running demo. For a clean machine, start with [Windows setup](#windows-setup). For a repeatable first run with populated evidence and a human investigation, use the [disposable browser lab](#disposable-lab).

1. Open the running developer app at **http://127.0.0.1:3001** on this workstation. A fresh checkout defaults to port **3000**. Use the exact configured loopback origin. From the repository root, run `.venv/Scripts/python.exe scripts/doctor.py --services`. The API's `/health/live` and `/health/ready` on **http://127.0.0.1:8000** should return 200. API readiness checks database/schema access. Detection freshness also depends on the continuous worker.
2. The dashboard root opens the sign-in form for a signed-out browser. Open `data/generated/local-demo/credentials.json` privately in your editor. Enter **Workspace** `synthetic-lab`, **Username** `viewer`, `analyst` or `admin`, and that account's individually generated **Password**. Choose **Sign in**. Use separate browser profiles or sign out between roles. The sensor identity is for the machine client. Keep the private file, environment values, credentials, cookies, request headers and tokens out of reports, screenshots, traces and terminal output.
3. Start as viewer. In **Overview**, check the synthetic workspace, **Retained records as of** timestamp, inventory, contact/visibility and alert summaries. Open **Devices**, **Sensors**, **Alerts** and **Incidents**. In **Alerts**, open **Saved filter retention** and check the disabled personal period. As analyst, repeat with **Network events** available. As admin, inspect **Users**, **Audit** and **Settings**, including **Source retention**, **Browser session retention**, **Revoked sensor proof retention** and **Heartbeat diagnostic retention**, and close any review dialogs without approving changes. Open an investigation to see its hold revision and retention clocks, then open and cancel **Review place hold** on an unheld case. Use **Sign out** when finished.

Treat the running developer app as read-only for product testing apart from normal sign-in and sign-out. Perform investigation writes, configuration, enrollment, ingest/replay, retention and fault/recovery exercises in a disposable lab. Use only repository-reviewed synthetic network metadata. MediGuard collects it agentlessly and treats alerts as investigative signals and missing contact as a telemetry gap. Keep external AI disabled. Run this guide without sending anything to providers or SIEM destinations. Keep packet payloads, real patient or customer traffic, device-internal data, and device or clinical control actions outside the exercise. [Scope](01-product-scope.md) · [Agentless ADR](adr/ADR-0001-agentless-network-monitoring.md) · [Synthetic-data ADR](adr/ADR-0006-synthetic-data-and-nonclinical-boundary.md)

## Windows setup

Use native PowerShell and the Docker Desktop Linux engine. WSL is optional for this app path. Install Git, Docker Desktop, a Python bootstrap interpreter with pip, Node **24.22.2**, and pnpm **10.33.4**. The project-local uv pin is **0.13.7**, and the locked workspace selects Python **3.13.18**. Both Compose files pin PostgreSQL **18.7** by digest. Playwright downloads Chromium separately for the browser lab. Confirm project Node with `pnpm exec node --version` if your launcher uses a different global Node. [Environment setup](05-environment-setup.md) · [Topology ADR](adr/ADR-0011-development-and-session-topology.md)

### Fresh checkout

Open PowerShell at the root of a fresh MediGuard Git checkout on a new local setup or a disposable Windows host. Use the [recorded revision](#revisions-and-environments) to reproduce this guide. Start Docker Desktop and wait for its engine before running the commands. For an existing installation, first check service liveness and use the recovery path below if PostgreSQL is missing.

```powershell
git --version
docker context show
docker info --format '{{.OSType}}'
docker compose version
python -m pip --version
pnpm --version
pnpm exec node --version
```

Confirm Docker reports `linux` and the pnpm and project Node versions match the pins above. Check that local ports 5432, 8000 and the configured dashboard port are available before starting a fresh stack. The automated lab additionally needs ports 55432 and 3100. An existing listener must belong to the intended service before it is reused.

```powershell
python -m pip install --target .tools/uv uv==0.13.7
pnpm install --frozen-lockfile
.tools/uv/bin/uv.exe sync --locked --all-packages
.venv/Scripts/python.exe scripts/bootstrap_env.py
.venv/Scripts/python.exe scripts/mg.py infra-up
.venv/Scripts/python.exe scripts/mg.py db-migrate
.venv/Scripts/python.exe scripts/mg.py seed-demo
```

Bootstrap preserves existing ignored configuration. Privately confirm `AI_ENABLED=false`; leave provider keys unused and keep the SIEM sender inactive. With an existing database, coordinate a maintenance window, verify a backup, and stop its API and worker before migrating. The current developer checkout requires Alembic revision `0030_investigation_erasure`. Seed requires the development demo target on loopback PostgreSQL 5432. A fresh seed reports `created` and supplies fictional inventory, mappings, policies and private account delivery. An unchanged repeat reports `already_applied` and preserves provisioned data and credentials. Open `data/generated/local-demo/credentials.json` privately for sign-in. Generate events separately in the lab. If the private delivery is missing or stale after an account or sensor change, use authorized credential recovery or rotation. [Seed prerequisites and retry behavior](36-demo-seed.md)

Start each service in its own terminal at the repository root.

```powershell
# API on 127.0.0.1:8000
.venv/Scripts/python.exe scripts/mg.py api
# Continuous detection and sensor timers
.venv/Scripts/python.exe scripts/mg.py worker-follow
# Dashboard on the loopback origin configured in .env
.venv/Scripts/python.exe scripts/mg.py web
```

In a fourth terminal run the doctor and make the two local API probes below. Open the configured dashboard root in your browser and use the [Quickstart](#quickstart) sign-in. A first page load can wait for Next.js compilation. Readiness includes database and schema checks. Confirm the worker is still running in its own terminal, then use a synthetic fixture in the lab to prove it processes work.

```powershell
.venv/Scripts/python.exe scripts/doctor.py --services
(Invoke-WebRequest http://127.0.0.1:8000/health/live).StatusCode
(Invoke-WebRequest http://127.0.0.1:8000/health/ready).StatusCode
```

### Docker recovery after reinstall

1. Start Docker Desktop's Linux engine. Check the actual engine and owned resources with `docker context ls`, `docker compose version`, `docker ps -a` and `docker volume ls`. Identify the MediGuard developer service and its `mediguard_mediguard_pgdata` volume. PostgreSQL is on loopback **5432**. The disposable test project is separate on **55432** and uses tmpfs. Preserve unrelated services and all existing volumes.
2. If the original developer container and volume are intact, start the existing stopped service with `docker compose --env-file .env -f infra/compose/compose.yaml start db`. If only the container is gone, confirm the original volume identity, project and pinned image before running `.venv/Scripts/python.exe scripts/mg.py infra-up` to reattach it. Check `docker compose --env-file .env -f infra/compose/compose.yaml ps db` for healthy status. Recreate the temporary test service separately with `.venv/Scripts/python.exe scripts/mg.py infra-test-up` when needed. For an image change on populated storage, follow the [data-preserving PostgreSQL maintenance rehearsal](102-postgresql-security-update.md).
3. If the developer volume is missing, keep the API and worker stopped and identify the latest independently verified encrypted backup. Preserve the existing private configuration and seed delivery. Use `infra-up` to create the pinned database only for a confirmed empty recovery target. Restore the verified backup atomically following the runbook, compare schema, rows, indexes and audit at the backup point, and apply any newer migration after rehearsing it on a clone. A missing backup blocks recovery of the old data. A fresh synthetic lab has its own seed.
4. Start the owned API, worker and web services as above. Check readiness and verify the three roles. Record the backup point and any later changes it could not cover. [Docker reinstall recovery](110-docker-reinstallation-recovery.md) · [Private backup and restore](63-local-backup-and-restore.md) · [Schema0027 cutover rehearsal](153-schema0027-cutover-rehearsal.md)

## First investigation

1. As **analyst**, open **Alerts**. Select the network **Alert type**, then a seeded rule such as NET-001 or NET-003 if available. Choose **Apply alerts filters** and open a matching row. Read the rule/version, severity, evidence confidence and identity context separately. Follow **Original normalized records** for event evidence or **NET-003 event-time windows** for a failure snapshot. Check source and receive clocks where shown. Historical evidence should agree with the original mapping, approved policy, peer, port/transport and rule facts even after current configuration changes.
2. From **Related investigations**, open a linked incident when one exists. Review attached alerts, notes and activity. Return to **Network events** and filter by the available device or responder port. Open a matching **Normalized network event** and compare the source-time mapping, capture segment, recorded service and source/receive timing. A device drilldown under **Devices** also offers **Observed peer metadata** and **Review matching metadata**.
3. Switch to viewer. Repeat the alert and incident reads using their approved projections. **Network events** and human mutation controls should be absent. The event API should deny a viewer request. If network alerts or incidents are absent, record the actual empty state and repeat in the seeded isolated browser lab. The guide's [sensor and detections](#sensor-and-detections) section defines fixture-specific expectations.
4. For the complete journey, use a **disposable lab** and run the normal and anomaly fixtures under [Reviewed ingestion and replay](#reviewed-ingestion-and-replay). As analyst, choose a NET-001, NET-002 or NET-003 alert, open its original evidence and keep its reference for the next step. In [Incidents and notes](#incidents-and-notes), create a case, attach that alert, add a note, assign, resolve and reopen it. Check the case and original evidence still link in both directions. As admin, filter **Audit** to that investigation, look for actions such as `incident.created`, `incident.alert_linked`, `incident.note_added` and `incident.reopened`, then run the local chain check. The viewer should be able to inspect permitted evidence and history with write controls unavailable.

## Disposable lab

**Automated browser or API testing.** With the locked development tools ready, start the separate PostgreSQL test service and install the pinned browser.

```powershell
.venv/Scripts/python.exe scripts/mg.py infra-test-up
pnpm exec playwright install chromium
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/analyst.spec.ts --project desktop --headed --grep 'viewer reviews actual overview|admin completes a manual human investigation|local assistance requires edited source review'
```

`infra-test-up` creates missing ignored `.env.test` settings and starts the test database. The browser harness provisions a fresh random schema, private accounts, synthetic scenarios and a short-lived loopback API with AI disabled. Its web service uses port **3100** with separate build output. This selection runs three desktop journeys. Expect viewer drilldowns into real seeded evidence, a human investigation with durable history, and a local assistance draft that only becomes a note after explicit review and save. The harness drives sign-in and cleans up its schema and private delivery files. `--headed` lets you watch the run. Use [Automated checks](#automated-checks) for all desktop/mobile journeys and for PostgreSQL tests. When you own the test service and no suite is using it, `.venv/Scripts/python.exe scripts/mg.py infra-test-down` stops it and its tmpfs data can be discarded. [Browser harness](../scripts/app_e2e.py) · [First-run browser cases](../tests/app/analyst.spec.ts)

**Freely clicking through write workflows.** Follow [Fresh checkout](#fresh-checkout) in a separate disposable Windows VM or workstation. This keeps default ports and private account delivery separate from the developer app. Sign in with the lab's own credentials and use the walkthroughs as written. When finished, stop the lab's foreground services with Ctrl+C and run `.venv/Scripts/python.exe scripts/mg.py infra-down` **in that lab**. The task preserves volumes. [Seed behavior](36-demo-seed.md)

## Coverage matrix

Use each row as an acceptance item. Record the revision, role, fixture, observed result and a private evidence reference. **Demo** means inspect the local app with suitable seed/history. **Lab** means use isolated synthetic services for mutation, fault injection or repeatable assertion. **Branch lab** means use the specified implementation revision with separate services or disposable schemas. **In progress** means a tracked lifecycle has locally testable increments and named remaining phases. **Gated** means qualified infrastructure or authorization is needed. **Pending** means the retained feature has no end-to-end product path on this checkout. Mark gated and pending checks as such in your results. [Full retained feature ledger](28-implementation-roadmap.md#full-retained-feature-ledger) · [FR/NFR acceptance](02-requirements-and-acceptance.md) · [Issue backlog](22-issue-backlog.md) · [Engineering traceability](traceability-matrix.md)

| Priority and IDs | Feature, availability and test path |
| --- | --- |
| P0 FR-001/008/020, MG-014/022/023/051 | Three fictional profiles, inventory and static identity. **Demo/Lab**. All human roles inspect **Devices** and **Capture segments**. Admin registers, edits, archives and publishes scoped mappings. [Inventory and attribution](#inventory-and-attribution) |
| P0 FR-002/003/004/013/017, MG-024 through MG-026, MG-037/044/052 | Sensor registry, versioned credential issuance/rotate/revoke, heartbeat, declared scope and visibility episodes. **Demo/Lab**. All roles review summaries. Admin manages registry. Machine bearer authenticates sensor contact. [Sensor administration](#sensor-administration) · [Sensor and detections](#sensor-and-detections) |
| P0 FR-005/006/007, NFR-002/003, MG-030 through MG-037, MG-090 through MG-092 | Canonical reviewed fixture pipeline, replay, completion and outbox. **Lab** with sensor credential, worker and compiled-in fixture catalogue. Native header-only check is **Gated** by its pinned runtime. Live/PCAP producer, capture and payload-sentinel authorization remain gated. [Sensor and detections](#sensor-and-detections) |
| P0 FR-009 through FR-014, MG-040 through MG-047, MG-110 | Approved peer/service policies, NET-001/002/003, SYS-001 and original evidence integrity. **Demo/Lab**. Admin publishes. Analysts/admins inspect original event/window records. Viewers get selected incident/alert evidence. [Baselines](#baselines) · [Rule checks](#rule-checks) |
| P0 FR-014/015/017/020, NFR-006/007, MG-050 through MG-057, MG-094/096/106 | Overview, device/peer metadata, network events, alert/incident drilldown and app administration. **Demo/Lab**. [First investigation](#first-investigation) · [Monitoring navigation and accessibility](#monitoring-navigation-and-accessibility) |
| P0 FR-016/018, NFR-012, MG-054/062/094 | Manual/automatic investigations, notes, status, assignment, audit append and local verification. **Demo** for reads, **Lab** for writes and audit negatives. [Incidents and notes](#incidents-and-notes) · [Audit and settings](#audit-and-settings) |
| P0 FR-019, NFR-004/005/006, MG-020/021/060/061/094 | Admin/analyst/viewer access, session lifecycle, CSRF, paging, tenant and nested object authority. **Demo/Lab**. [Sign-in and user administration](#sign-in-and-user-administration) |
| P0 NFR-001/007/010, MG-001 through MG-005, MG-010 through MG-015, MG-063 through MG-065, MG-093/095/096, MG-105 through MG-109, MG-111 | Project setup, skills, schema/CI/contracts, browser accessibility, packaging, pin/scan/SBOM and release gates. **Lab/Gated**. Local app qualification is scoped. Fresh-machine/remote/independent gates and image failures remain open. [Windows setup](#windows-setup) · [Automated checks](#automated-checks) · [Evidence](#evidence-and-open-gates) |
| P1 FR-021, MG-070 through MG-075 | Bounded evidence bundle and provider-free cited facts, hypotheses, checks and editable draft. **Demo/Lab** with allowed evidence and human approval. Live provider conformance is **Gated** on reviewed data egress and retention, authorized repository-specific credentials and a separate acceptance run. [Investigation assistance](#investigation-assistance) |
| P1 FR-022, MG-080 | DNS enrichment, DNS rule and SNI where observable. **Pending/Gated**. Before any L7 collection, obtain the new ADR and explicit authorization. Then verify an approved field allowlist, privacy/retention, stable canonical ID with enrichment on/off, and rule positives and near misses when DNS is present, absent or outside scope. |
| P1 MG-081/098 | DHCP/ARP identity, ambiguity and identity-change signals. **Pending/Gated**. Requires an approved passive adapter. Future lab checks cover conflicting/expired leases, segment isolation, unresolved ambiguity and original source-time identity. The separate connection-volume increment is **In progress** on `codex/mg098-volume`. Original volume evidence and filters have an opt-in [lab path](#connection-volume-lab) in checkpoint168. Its schema checks are available with `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_baseline_constraints.py -k connection_limit`. Expect eight storage and migration cases. [Volume plan](mg098-connection-volume-plan.md) [Static identity available now](#inventory-and-attribution) · [Existing identity boundary coverage](../tests/integration/test_static_identity.py) |
| P1 FR-023, MG-082 | Bounded selected event/incident CSV. **Demo** inspection, **Lab** download and audit. Analyst/admin only. [CSV and saved filters](#csv-and-saved-filters) |
| P1 MG-097 | Per-user event/alert/incident saved filters and richer notes. **Demo/Lab**. Roles follow the resource. Notes require investigation write authority. [CSV and saved filters](#csv-and-saved-filters) · [Incidents and notes](#incidents-and-notes) |
| P1 NFR-008, MG-093/098/099 | Connection-volume policy, runtime and evidence are **Lab/Partial** under MG-098. Identity rules remain **Pending/Gated**; volume assistance, forwarder and local restore/upgrade have branch evidence, while shared promotion remains pending. Extended observability and load/resilience **Lab/Gated**. Local outage, duplicate/restart and bounded capacity cases exist. Future rules need threshold/version, near-miss and ambiguous identity tests. [Rule checks](#rule-checks) · [Automated checks](#automated-checks) |
| P1 NFR-009/011, MG-066/067/093/099 | Source, browser-session, revoked sensor proof, heartbeat diagnostic and private saved-filter policies, cleanup, source fences, durable receipts and audit. The worker reclaims expired rate buckets. **Demo** read-only, **Lab** for approval, cleanup and restore. **In progress** under MG-066. Investigation, evidence, configuration and audit lifecycles remain pending. Managed/off-host recovery is **Gated**. Minimum local restore is also a P0 release gate. [Retention and recovery](#retention-and-recovery) · [Current state](implementation-state.md) |
| P1 FR-016/018, NFR-011, MG-066/067 | Administrator investigation holds and closure clock. **Demo / Lab** on schema `0030_investigation_erasure`. Hold decisions apply to manual, network and sensor investigations. Review, explicit approval, receipts and exact recovery are available. The investigation retirement API, receipt lookup and restore verifier are available in the schema 0030 branch lab. The branch dashboard supports explicit administrator approval and subsequent receipt lookup. The schema 0030 shared demo supports this review with its policy disabled by default. [Checkpoint164](164-investigation-retirement-local-promotion.md) [Investigation holds](#investigation-holds) |
| P2 MG-083/084 | OCSF/ECS adapters and approved fixture-only Elastic/SIEM delivery. **Lab** for conversion and mocked transport. **In progress/Gated** for MG-084. Stored application delivery needs destination approval, a qualified receiver and independent consumer acceptance. [Adapters and approved SIEM fixture](#adapters-and-approved-siem-fixture) |
| P2 MG-085/100 | CMMS/biomed, NAC, DNS/DHCP and LLDP. Synthetic file imports (CMMS, NAC, LLDP) are **Lab** only (ADR-0057, c015; local lab only, external gate open). Vendor APIs, customer contracts and real feeds remain **Pending/Gated**. |
| P2 MG-089 | Managed multi-tenant onboarding/admin. **Pending**. Tenant and object isolation **Lab** now. Future test provisions and deprovisions a separate tenant and verifies operator isolation and audit throughout. [Existing authorization coverage](../tests/integration/test_auth_boundaries.py) |
| P2 MG-101 | Customer Linux appliance, packaging, HA and fleet. **Pending/Gated**. Needs capture approval, signed updates, capacity and DR evidence. Future test covers verified installation/update/rollback, failover and preserved data. |
| P2 MG-086/087/102 | Enterprise SSO/MFA, customer PKI/mTLS and managed secrets. **Pending/Gated**. Future enterprise acceptance covers enrollment, revocation, rotation, expiry, emergency access and recovery. [Existing session coverage](../tests/integration/test_auth_api.py) · [Existing bearer coverage](../tests/integration/test_sensor_api.py) |
| P2 MG-088 | WORM and external audit anchoring. **Pending/Gated**. Qualify independent immutable storage, credentials and a verifier. Acceptance must detect missing or rewritten history against the trusted anchor and retain the anchor when the application database is lost. [Existing local verification coverage](../tests/integration/test_audit_boundaries.py) |
| P2 MG-102/103 | Formal incident response, support/vulnerability handling and DR. **Pending/Gated**. Future acceptance requires named owners, support policy and exercised RPO/RTO. [Existing owned restore rehearsal](#recovery-rehearsal) |
| P2 MG-104 | Regulatory impact, QMS and independent conformity. **Gated**. Qualified intended-use/jurisdiction review and independent assessment are the acceptance route. No app action or local suite establishes conformity. |
| OD-005, MG-104 separate conditional track | Optional QNX lab traffic source and future device-side/vendor integration. **Gated**. An approved synthetic lab would first verify observable network metadata and capture scope while preserving the target image. Device-side work requires explicit new approval, an ADR and safety/change-control review. The fixture path exercises the app with no QNX hardware. |

## Browser walkthroughs

### Monitoring navigation and accessibility

- **All roles, demo.** In **Overview**, compare the synthetic workspace label, retained-record timestamp, alert counts and sensor contacts to their drilldowns. Open an alert and related incident, then return to the list. Check the current filters and permitted links. In **Alerts**, use a rule with no matches to check the empty state. Check severity, evidence confidence and identity confidence as separate fields.
- **All roles, lab.** Navigate in desktop and mobile widths using Tab, Shift+Tab, Enter and Escape. Check visible focus, dialog focus return, nested evidence links and labels. Use the browser suite to simulate a failed or late read. An error should expose an explicit retry, and inaccessible or signed-out data should stay hidden. The analyst spec exercises the real drilldowns, error states, keyboard and Axe assertions. Run `.venv/Scripts/python.exe -m scripts.app_e2e tests/app/analyst.spec.ts`.

[Browser monitoring and keyboard coverage](../tests/app/analyst.spec.ts) · [Monitoring API read coverage](../tests/integration/test_monitoring_reads.py)

### Sign-in and user administration

| Actor | Expected access |
| --- | --- |
| Signed out | Sign-in form at the dashboard root. Protected session and data requests return 401. |
| Viewer | Overview, Devices, Capture segments, Sensors, Baselines, Alerts and Incidents. Approved evidence projections and private filters for readable resources. |
| Analyst | Viewer read surfaces plus Network events, full authorized evidence, shown CSV actions, local assistance preparation and human investigation writes. |
| Admin | Analyst surfaces plus Users, Audit and Settings, and registry, mapping, baseline and retention administration. |
| Sensor | Dedicated bearer-authenticated heartbeat and reviewed source/ingest operations for its bound scope. Browser sign-in uses separately provisioned human accounts. |

- **All human roles.** Sign in, refresh, navigate, then sign out. Sign-in restores the current role. Sign-out returns to the sign-in screen and old protected views are cleared. In the lab, test a wrong password and session revocation from another browser context. A failed restore should offer an explicit retry or fresh sign-in when applicable. Under rate limiting, wait for the server-provided retry window.
- **Admin, lab.** Go to **Users → Create workspace user**. Choose a fictional username/display name, a private initial password and **Workspace role**. Choose **Review user change**, confirm and approve. Open **Review user …**, use **Change user access** to change role or active state, then **Revoke user sessions**. Verify role-dependent navigation and revoked/deactivated-session behavior from the other profile. Use a disposable secondary account for self-authority and stale-write tests. An analyst or viewer should see no **Users** entry and receive denial from the corresponding API. Initial passwords do not reappear in details or audit.
- **Lab automated boundaries.** Exercise expired and missing sessions, CSRF, wrong roles, tenant ownership and nested foreign-parent references using the auth/resource suites. The integration suite provisions distinct tenants and submits a known foreign ID or cursor with a valid local session. Check denial, hidden foreign details and no changes to unrelated rows. A conflict or uncertain write calls for **Refresh and review** before a fresh approval.

[User lifecycle browser coverage](../tests/app/users.spec.ts) · [Session browser coverage](../tests/app/session-visibility.spec.ts) · [Auth and tenant boundary coverage](../tests/integration/test_auth_boundaries.py)

### Inventory and attribution

- **All human roles.** The seed supplies a fictional patient monitor (`DEV-PM-01`), infusion pump (`DEV-IP-01`) and ventilator (`DEV-VENT-01`). In **Devices → Review DEV-PM-01** or another seeded device, inspect inventory, baseline context and peer metadata. Go to **Capture segments** and open a segment to compare configured scope with observed evidence. Test paging and empty state. Viewer sees selected evidence. Analyst/admin can follow an authorized metadata drilldown.
- **Admin, lab.** **Devices → Register device**. Enter a unique fictional reference and name, choose a lab capture segment and **Save inventory**. Open it, use **Edit inventory** and finally **Archive record**. Verify readback and that existing evidence remains readable. Try a duplicate or invalid field. Analyst/viewer should have no inventory write controls.
- **Admin, lab.** **Capture segments → Create capture segment → Review capture segment → Approve capture segment**. On a device open **Static identity configuration → Create static mapping**, select the synthetic IP, scope and confidence, then review and approve. Use **Draft mapping revision → Review mapping approval → Approve mapping revision** for an effective change or retirement. Compare events before/after the revision and different scopes. Unknown or ambiguous identity remains unresolved; no cross-segment attribution. Competing edits require a fresh review, and archived parents cannot receive new mappings. [Historical identity](34-inventory-and-static-identity.md) · [Record-time ADR](adr/ADR-0031-server-record-time-for-static-mappings.md) **Segment lifecycle ([ADR-0062](adr/ADR-0062-capture-segment-lifecycle.md)).** On **Capture segments** an admin sees **Edit segment**, **Archive segment** (a dialog asking for a reason) and, for archived ones, **Restore segment**. Edit changes the name, description and declared scope only (the slug is permanent); a second admin saving from a stale card gets "refresh and review". **Revision history** on each card lists every version with its change, time and the reason given. Archived segments are hidden until **Show archived** is ticked, carry an **Archived** badge and refuse new mappings, sensors, hardware bindings and baseline revisions with a clear message; existing events, mappings and alerts still resolve to the segment as it was. Analysts and viewers see the list and history but no write controls. Browser check: `tests/app/segments.spec.ts`.

[Inventory browser coverage](../tests/app/inventory.spec.ts) · [Mapping browser coverage](../tests/app/identity.spec.ts) · [Historical identity coverage](../tests/integration/test_static_identity.py)

### Sensor administration

- **All human roles.** **Sensors → Review sensor …**. Compare declared mode/scope, last contact and **Reported sensor diagnostics**. Unknown counters and fixture capture state must remain honest. Stale contact can coexist with unknown coverage.
- **Admin, lab.** **Sensors → Register sensor**. Choose a lab segment and fixture mode, then **Review sensor administration** and approve. If testing one-time delivery, reveal in private, dismiss with **Discard credential view**, refresh and confirm it cannot be retrieved again. Open the new sensor, choose **Rename sensor**, and confirm the new label appears with the same sensor/segment identity. Then use **Rotate sensor credential** and approve, followed by **Revoke sensor credential**. Machine integration cases verify old, rotated and revoked token behavior and deny another tenant's scope. Registry reads and audit must omit raw tokens. Analyst/viewer cannot administer sensors. For a lost response inspect the registry and review any deliberate new rotation. [Sensor boundary](35-sensor-credentials-and-heartbeat.md) · [Browser one-time delivery](56-sensor-administration-workspace.md)

Use a newly registered test sensor for this lifecycle so the separate seed sensor remains available for the fixture replay. [Sensor browser coverage](../tests/app/sensors.spec.ts) · [Sensor API coverage](../tests/integration/test_sensor_api.py)

### Baselines

On the configuration retention candidate, sign in as an administrator and open **Devices**. Open **Approval history**, select a baseline version and expand **Review baseline revision retention**. Each mapping history also offers a review for its selected version. Compare the selection window, original references and replay overlap. Mapping review identifies truncated identity evidence separately. Viewer and analyst history lacks the administrator review control. [Checkpoint192](192-configuration-retention-review.md)

- **All human roles.** **Baselines** or **Devices → Review baseline in this segment**. Choose a device and capture scope; read approved peers/services, current context and paged immutable history. Check service, port and transport as separate fields. Actual service may be unknown.
- **Admin, lab.** Choose **Draft baseline approval**. Use **Add approved peer** or **Add service tuple**, enter rationale and review the entire publication, then **Approve publication**. Compare immediate and scheduled UTC revisions or retirement using **Publication state** and revision history. New eligible evidence should use the effective policy. Old alerts keep the original approval and evidence. Review validation for duplicates, invalid scope and stale competing drafts. Analyst/viewer can inspect approved context without publishing. [Baseline workflow](54-baseline-approval-workspace.md)

Use the combined scenario test for a controlled historical before/after comparison. The canonical fixture has fixed November 2026 source times. A publication effective now can apply after those times. [Baseline browser coverage](../tests/app/baselines.spec.ts) · [Revision history coverage](../tests/integration/test_baseline_history.py) · [Combined TCP scenarios](../tests/integration/test_forwarder_tcp.py)

### Incidents and notes

- **Analyst/admin, lab.** **Incidents → Create manual investigation**. Enter a fictional **Investigation title** and **Human investigation summary**, review the human action and save. Open the case and use **Attach alert** to select synthetic evidence. Use **Change assignee** to select an eligible workspace user, then **Mark under review**, **Resolve investigation** with a reason and **Reopen investigation** explicitly. Check related case links from the alert, current assignee, status, history and corresponding audit actions. Test a stale version, duplicate attachment or invalid state transition through the isolated suite. Refresh after a conflict. Use **Retry original action** only when the app offers the exact reviewed retry.
- **Analyst/admin, lab.** On an incident select **Add note**, enter **Investigation note** and choose **Note format**. Plain text displays its characters literally. For Markdown use a harmless heading or emphasis, **Review note**, inspect **Note preview** and the source, then **Save reviewed note**. Confirm the immutable note and history after reload. The lab suite covers unsafe formatting boundaries and delayed/lost acknowledgement. Viewer can inspect permitted incident records and notes with no human mutation controls. [Human workflow](51-human-investigation-workflow.md) · [Notes](100-safe-formatted-note-ui.md)

[Investigation browser coverage](../tests/app/analyst.spec.ts) · [Workflow API coverage](../tests/integration/test_investigation_workflow.py) · [Note format coverage](../tests/integration/test_note_formats.py)

### CSV and saved filters

- **Analyst/admin, lab.** Open **Network events** or **Incidents**, apply filters, then select individual rows or **Select all rows on this page** in **Selected metadata CSV**. Use **Download selected CSV**. Verify the actual file matches selected authorized rows, with bounded columns and spreadsheet-safe text. Open as text when checking formula-like synthetic values. Audit should record the bounded export. Viewer cannot export. Check empty selection, overflow, page/filter changes, session loss and cancelled or failed preparation with the browser and API tests.
- **Authorized reader, lab.** At **Alerts**, **Incidents** or **Network events**, change supported predicates and apply them. Under **Saved filters**, choose **Save as new filter**, enter a fictional name, reload, select it and **Apply saved filter**. Then test **Replace saved filter** and **Delete saved filter** with review. The same owner should recover the exact predicates. A separate account cannot see/use the preference. Viewer is limited to resources it may read. Stale/uncertain changes require a refresh and fresh review. [CSV](96-selected-metadata-csv-ui.md) · [Saved filters](98-private-saved-filter-ui.md)

[CSV browser coverage](../tests/app/csv.spec.ts) · [CSV API coverage](../tests/integration/test_exports.py) · [Saved filter browser coverage](../tests/app/saved-filters.spec.ts) · [Filter ownership and lifecycle coverage](../tests/integration/test_saved_filters.py)

### Investigation assistance

- **All human roles with evidence access.** In an eligible alert or incident inspect the authorized evidence and source citations. The local typed evidence bundle is also exercised via the API tests. Source limits and field allowlists apply to the selected record kind.
- **Analyst/admin, lab.** On an incident open **Investigation assistance → Prepare investigation draft**. Inspect the prepared explanation and retained citations. Choose **Review and edit as note**, edit the draft in the ordinary note workflow, review and explicitly save. Verify no note or status change was made before human save. Cancel a pending preparation and check for stale authority or lost source evidence. Viewer cannot prepare a draft. Output should distinguish observed facts from hypotheses and checks and avoid control/clinical instructions. Local deterministic output and isolated mock-provider tests cover failure and rejected claims. Do not enable AI or attach a real key for this exercise. [Bundle](104-local-evidence-bundle.md) · [Assistance UI](109-assistance-review-ui.md) · [Provider boundary](adr/ADR-0008-ai-external-egress-disabled-by-default.md)

[Assistance browser coverage](../tests/app/analyst.spec.ts) · [Authorization and mocked API coverage](../tests/integration/test_assistance_api.py) · [Provider config tests](../apps/api/tests/test_ai_configuration.py) · [Claim validation tests](../apps/api/tests/test_ai_claims.py)

### Audit and settings

- **Admin.** **Audit → Audit history**, apply an action/resource/time filter, open **Review audit sequence …**, and inspect exact sequence, actor/action, redacted metadata and recorded time. Under **Local audit verification** choose **Run local chain check**. Expect a verified result at its reported head, or a truthful incomplete/inconsistent/unavailable state. In the lab, compare against a known mutation and run the tamper/bounded checks. Privileged rewrite detection requires the separate external anchoring commitment. Analyst/viewer have no **Audit** navigation or API authority.
- **Admin.** **Settings** shows inherited/configured workspace label provenance and **Read-only application boundaries**. In the lab only, **Edit workspace label → Review label change → Approve workspace label**. Refresh and sign in as another role to verify the minimal header label changes without administrative metadata. Test stale review, rejection and reset to inherited. Analyst/viewer do not receive full settings authority. Treat **Source retention** as its own operational policy and follow the lab-only workflow below. [Audit](59-audit-workspace.md) · [Settings](61-workspace-settings-ui.md)

[Audit browser coverage](../tests/app/audit.spec.ts) · [Audit boundaries and verification coverage](../tests/integration/test_audit_boundaries.py) · [Settings browser coverage](../tests/app/settings.spec.ts) · [Workspace settings API coverage](../tests/integration/test_workspace_settings.py)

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

Wait for `"status": "complete"` for each invocation and record the four synthetic source session references. The last two invocations should return the same reference. As analyst/admin, use **Network events → Source session reference**, apply one reference at a time and expect 1 normal, 1 new-peer, 1 new-port and 6 failure records. Wait for the worker before checking the corresponding alerts. The seed's service tuple is scoped to its approved peer, so a new peer can independently match NET-002 as well as NET-001.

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

[Scenario catalogue](09-simulator-scenarios.md) · [All 13 reviewed inputs and exact regression expectations](../data/fixtures/metadata-v1/README.md) · [Rule scenario coverage](../tests/integration/test_app_scenarios.py) · [TCP replay and invalid-input coverage](../tests/integration/test_forwarder_tcp.py) · [Visibility gap coverage](../tests/integration/test_sensor_gaps.py) · [Positive-evidence integrity](103-positive-evidence-integrity.md)

### Connection-volume lab

In the isolated schema 0032 branch, run `.venv/Scripts/python.exe -m scripts.app_e2e --volume-scenarios volume-evidence.spec.ts`. The fixture loader uses the ordinary machine API, retries and completion, then drains the actual worker. All roles filter NET-004 alerts and related incidents. Analysts/admins see exact original counters, total and limit, including a total above signed 64-bit range. Viewers see bounded provenance. A later larger approval leaves original evidence unchanged.

The 18 desktop/mobile cases cover missing/inconsistent facts, equality, a zero limit, excessive individual values, malformed wire text and explicit read recovery, plus a viewer response with unexpected counters. The lab is separate from shared schema 0030. Volume assistance, ordinary forwarder and encrypted logical restore/upgrade have the evidence below. Protected shared promotion remains pending. [Checkpoint168](168-original-volume-evidence-dashboard.md)

## API checks

Use the isolated PostgreSQL tests for direct requests. They provision the relevant roles, sensor credentials and synthetic resource IDs and make real requests against a disposable application. The [checked OpenAPI contract](../packages/contracts/openapi.json) supplies methods, input schemas, pagination and error envelopes. Browser operations go through the same-origin `/api/v1` proxy. Cookie-authenticated writes require the session's CSRF value and allowed Origin. Machine operations use a sensor bearer. Keep authentication material in the harness.

| Fixture or role | Operation and expected result | Important negative |
| --- | --- | --- |
| Signed-out browser, then viewer/analyst/admin | Call `GET /api/v1/auth/me` before and after login. In the session integration tests call `POST /api/v1/auth/rotate-session` and verify the replacement session works. | Signed-out, expired and replaced sessions receive 401. Missing CSRF on a protected write is rejected. A viewer's `GET /api/v1/events` receives 403. |
| Admin with fictional inventory and a seeded scope | Exercise `POST /api/v1/devices`, `POST /api/v1/device-mappings/{mapping_id}/revisions` and `POST /api/v1/devices/{device_id}/baseline/revisions` through the inventory, mapping and baseline tests. Read back the device and exact effective revision, and compare old evidence after publication. | Ordinary readers lack write authority. Foreign parents fail closed and competing publications return a conflict. |
| Reviewed fixture and sensor bearer | Follow source registration and ingestion above. Submit completion with `POST /api/v1/sensor/source-sessions/{source_id}/complete`. Read `GET /api/v1/sensor/source-sessions/{source_id}` and `GET /api/v1/sensor/source-sessions/{source_id}/completion`. Verify original source identity and durable outcome through timeout/replay. | Browser authority cannot authenticate a machine call. Reject wrong sensor/scope, changed batch identity and premature completion. An approved expired source stops accepting machine work. |
| Analyst/admin and scenario alerts | Read `GET /api/v1/alerts/{alert_id}/evidence` and `GET /api/v1/alerts/{alert_id}/failure-snapshots`. Follow accessible event references and page through filtered event/incident lists. | Check limits, opaque cursors and wrong parent/tenant IDs. A viewer receives the approved projection. Foreign detail IDs do not disclose records. |
| Analyst/admin and an isolated investigation | Trace `POST /api/v1/incidents`, `POST /api/v1/incidents/{incident_id}/alerts`, `PATCH /api/v1/incidents/{incident_id}/assignment`, `PATCH /api/v1/incidents/{incident_id}/status` and `POST /api/v1/incidents/{incident_id}/reopen` in the workflow test. Read back the case and history after the approved actions. | Verify wrong-role denial, stale-version conflict and explicit rejection of a foreign alert. |
| Analyst/admin exporting, and authorized reader saving filters | Exercise `POST /api/v1/exports` with the selected synthetic rows and `POST /api/v1/saved-filters` with supported predicates. Verify the file and audit, and read back the owner's filter. | Viewer export is denied. Unknown or unauthorized selections fail without files containing foreign data. Another owner cannot retrieve or mutate the filter. |
| Authorized reader with a seeded incident | Read `GET /api/v1/incidents/{incident_id}/evidence-bundle` with the incident kind. Compare cited records and bounded minimized input. As analyst/admin, `POST /api/v1/incidents/{incident_id}/assistance` prepares local output with external AI disabled. | Test mismatched kind, unauthorized evidence and invalid request fields. Preparation requires write authority. Mocked provider errors and rejected claims leave the case unchanged. |
| Administrator with seeded audit and retention | Read `GET /api/v1/audit/verify`, `GET /api/v1/retention-candidates/{source_id}` and `GET /api/v1/retention-sessions`. Check the sensor proof preview at `GET /api/v1/retention-credentials` and heartbeat diagnostics at `GET /api/v1/retention-heartbeats`. In the lab, reconcile approvals with `GET /api/v1/retention-runs/{run_id}`, `GET /api/v1/retention-session-runs/{run_id}`, `GET /api/v1/retention-credential-runs/{run_id}` and `GET /api/v1/retention-heartbeat-runs/{run_id}`. | Lower roles are denied. Check protected source eligibility, competing versions and foreign run references. Audit verification reports bounded or inconsistent history accurately. |

```powershell
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_auth_api.py tests/integration/test_auth_boundaries.py tests/integration/test_browser_wire_contracts.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_source_sessions.py tests/integration/test_source_completion.py tests/integration/test_ingestion.py tests/integration/test_event_reads.py tests/integration/test_evidence_bundle.py tests/integration/test_assistance_api.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_audit_api.py tests/integration/test_audit_boundaries.py tests/integration/test_retention_api.py tests/integration/test_session_retention.py
```

## Retention and recovery

The ordinary demo seed provides no pre-aged cleanup fixtures. For repeatable approval and receipt checks use `--retention-scenarios` with the [administrator retention spec](../tests/app/retention.spec.ts) or the [personal saved-filter spec](../tests/app/saved-filter-retention.spec.ts). It sets up aged source and batch cases in its own schema. The batch cases use a **1 day** test period, verify the policy readback and reconcile a deliberately lost response by the original reference. For source purge and actual recovery assertions, use the PostgreSQL suites and restore rehearsal below. For freeform browser testing, use only your disposable workstation and let the intended records age past the policy cutoff. Use the harness for cases that need a known failed run or controlled historical records.

### Source retention

1. **Admin, demo inspection.** Go to **Settings → Source retention**. Check the displayed enabled/disabled policy, period and version. The recorded developer promotion left it unconfigured, version 0. Inspect **Synthetic source review** and **Source eligibility** without approving. Analyst/viewer cannot access the settings routes.
2. **Admin, disposable only.** Run the retention browser command below for exact aged and failed candidates. For freeform UI testing a disposable source must actually be old enough under server UTC, completed, fully evaluated and unpinned by retained evidence. A fresh interactive seed alone cannot make such a candidate. **Edit retention policy** → **Enable completed-source retention** → enter **Retention period in days** and **Approval rationale** → **Review policy change** → confirm and **Approve retention policy**. This establishes policy. A separately approved eligible source is required to start deletion.
Expand **Positive evidence dependencies** after selecting a reviewed source. Verify the source and case counts, hold state and unfinished-source count. Select another source and confirm the disclosure closes. On a source with positive evidence, confirm the existing cleanup option stays unavailable. [Dependency review](176-positive-evidence-dependency-review.md)

3. In **Synthetic sources**, choose **Review source …** and inspect blockers. A source with retained evidence must stay protected. For an eligible synthetic source choose **Review source cleanup**. Review permanent expiry and approve with **Approve cleanup**. Check the run reference and status. The fence takes effect with approval, before worker deletion. In the isolated API/worker suite, verify hidden/expired normal reads and exports, blocked new machine submissions/replay, bounded progress and audit, and preservation of pinned evidence and other-tenant data.
4. For stale or lost approval, use **Refresh and review** to reconcile the exact original source/run before taking further action. For an owned failed run choose **View retention run … → Review retry → Retry cleanup** with confirmation. Verify the same fence and run, preserved progress and version-checked resumption. The browser harness drives browser review and schedules the authorized run. Separate integration/restore cases exercise worker completion, rollback and partial purge. Disabling policy cannot reverse an approved fence. [Retention UI](123-retention-settings.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md) · [Lifecycle plan](mg066-retention-plan.md)

### Browser session retention

1. **Admin, demo inspection.** Open **Settings → Browser session retention**. The developer cutover left the period disabled, with no eligible batch or cleanup receipt. Inspect the policy editor and close it without approving. The analyst and viewer lack administrator Settings authority.
2. **Admin, disposable only.** Use the retention browser command below for synthetic sessions old enough for removal. Open **Edit browser-session policy**, enable expired browser-session retention, enter the period and rationale, and review and approve the policy. The completed-source period stays the same. Both periods share a policy revision.
3. Review the server cutoff and eligible count, then choose **Review session cleanup**. Note the approval reference and confirm permanent removal. The receipt shows the actual cutoff and removal count, bounded to 100 sessions. Check that the current login and login audit history still work.
4. If a response is lost, use **Refresh and review** to check the original approval reference. A deliberate retry uses the same reference and version. After a full reload, use **Find a cleanup receipt** and that reference. Try the wrong role, stale policy, and duplicate approval in the isolated suite. [Browser workflow](130-browser-session-retention-settings.md) · [Developer promotion](133-browser-session-retention-local-promotion.md)

### Revoked sensor proof retention

1. **Admin, demo inspection.** Open **Settings → Revoked sensor proof retention**. The developer cutover left it disabled with zero eligible proofs. Open **Edit sensor proof policy**, then close the dialog without approval. As viewer, confirm there is no Settings entry and the preview API returns HTTP 403.
2. **Admin, disposable only.** Run the prepared retention browser suite below. Its owned test fixture includes old revoked credentials. Open **Edit sensor proof policy**, enable the policy, enter days and a rationale, and review and approve the policy. Source and browser-session periods keep their own values. All periods share one policy revision.
3. Check the server cutoff and batch size. **Review sensor proof erasure** shows the approval reference and describes permanently clearing stored token hashes and key fingerprints from up to 100 revoked credentials. Approve one batch. The receipt reports the actual cutoff, count, administrator and time. The credential IDs and original evidence links are retained.
4. On a lost response, use **Refresh and review** to check the original reference. Explicitly review that same operation before retrying. After a reload, open **Find a proof erasure receipt** with the original reference. The API suite verifies a revoked token receives 401 and its replacement can recover the original heartbeat, ingest and completion results. Also check stale policy, cross-tenant access and the 100-proof limit. [Settings walkthrough](136-revoked-sensor-proof-settings.md) · [Local promotion](138-revoked-sensor-proof-local-promotion.md)

### Heartbeat diagnostic retention

1. **Admin, demo inspection.** Open **Settings → Heartbeat diagnostic retention**. The live panel shows a disabled period and no eligible batch. Open **Edit heartbeat diagnostic policy** and close it without approval. A viewer has no Settings access and the heartbeat preview API returns 403.
2. **Admin, disposable only.** Run the prepared retention browser suite below for eligible historical heartbeats. Enable the policy with a period and rationale, then review and approve it. Refresh the preview and compare the server cutoff and bounded count. The other three retention durations retain their values.
3. Open **Review heartbeat diagnostic erasure**, note the reference and approve one batch. The receipt shows the actual cutoff and number of heartbeats whose diagnostic fields were erased, up to 100. Verify latest diagnostics and the visibility trail remain available. The API tests verify the original replay timestamp and reject a changed request with the same heartbeat key.
4. Use **Refresh and review** after an unconfirmed response and check that same reference. Retry requires explicit review. After reload, use **Find a heartbeat erasure receipt** for the reference you recorded. [Heartbeat Settings](142-heartbeat-diagnostic-settings.md) · [Local promotion](144-heartbeat-diagnostic-local-promotion.md)

The existing worker also reclaims expired authentication rate buckets in bounded groups while the app is idle. Check the `expired_rate_buckets` worker report or exercise `tests/integration/test_rate_bucket_retention.py` with the isolated PostgreSQL test service. The lab checks boundary times, locked rows and preserved active budgets. [Worker retention](139-auth-rate-bucket-retention.md)

[Source approval and retry](../tests/integration/test_retention_api.py) · [Source purge and pin coverage](../tests/integration/test_retention_purge.py) · [Browser session cleanup](../tests/integration/test_session_retention.py) · [Revoked proof erasure and replay](../tests/integration/test_credential_retention.py) · [Heartbeat erasure and replay](../tests/integration/test_heartbeat_retention.py) · [Rate-bucket expiry](../tests/integration/test_rate_bucket_retention.py)

### Private saved-filter retention

1. **Owner, demo inspection.** Open **Saved filter retention** beside Saved filters in **Alerts** or **Incidents**. Analysts and administrators can also open it in **Network events**. Expect a disabled period, policy version 0, an available receipt lookup and no batch approval action. Open **Edit saved filter period**, then press Escape. Focus returns to the edit button. For viewers, the event-filter list returns HTTP 403.
2. **Owner, disposable only.** Run the personal browser command below for fictional aged and recent filters. Open **Edit saved filter period**, enable retention, enter **1** day, then **Review filter period** and **Save filter period** with consent. Policy changes set eligibility. Removal requires separate approval and uses the last saved change.
3. Choose **Review filter cleanup**. Note the reference and confirm one batch. The receipt reports the actual cutoff and number removed. The prepared viewer lab removes the two older filters and preserves the recent one. Disable the period and look up the same receipt from another saved-filter view.
4. If approval is unconfirmed, choose **Close and review records** to check the original reference. An intentional retry uses the same reference when its policy still applies. After a reload, enter the reference in **Filter cleanup approval reference** and select **Look up filter receipt**. A different account receives HTTP 404. Use the automated cases for the rejected owner response and missing-then-recorded receipt. [Browser acceptance](147-saved-filter-retention-ui.md) · [PostgreSQL approval coverage](../tests/integration/test_saved_filter_retention.py) · [Recovery coverage](../tests/integration/test_saved_filter_recovery.py)

### Investigation holds

**Developer demo inspection.** Sign in as administrator, open **Incidents**, and review a manual, network or sensor investigation. The **Investigation retention hold** panel shows its hold revision, resolution time, retention age basis and latest operation. If the hold is empty, expect **No hold recorded** and revision 0. Open **Review place hold** and press Escape. The dialog closes and focus returns to the trigger. Analyst and viewer case pages omit the hold panel, and the hold and receipt endpoints return HTTP 403. [Live acceptance](154-investigation-hold-local-promotion.md)

**Disposable browser lab.** Create an open synthetic manual investigation. Choose **Review place hold**, review both versions and the operation reference, check consent, then choose **Place hold**. Expect **Hold active** and the original receipt. Resolve the case and verify the age basis stays absent while held. Choose **Review release hold**, approve the current versions, and verify **Hold released** at revision 2. For an ambiguous response, choose **Close and review records** to check the original reference. If the receipt is absent and the versions match, review the same decision before an exact retry. Use **Look up hold receipt** with its original reference after a page reload. [Browser lab](152-investigation-hold-ui.md)

**Disposable API exercise.**

1. Start the app in its own disposable environment, migrate to `0030_investigation_erasure`, seed and sign in as admin. Under **Incidents**, create an open manual case titled `Synthetic hold case` with a fictional summary and get its `incident_id` from the create response. Send the following requests through the lab's same-origin `/api/v1` proxy using the signed-in browser session. For writes set `Content-Type: application/json` and send the session's `csrf_token` from `GET /api/v1/auth/me` in `X-CSRF-Token`. Keep those values in memory and out of captured evidence. Use `kind=manual` on each hold or receipt request for this case.
2. `GET /api/v1/incidents/{incident_id}/retention-hold?kind=manual` returns HTTP 200 with `hold_version: 0`, `held: false`, and null `closed_at` and `retention_age_basis_at`. `PATCH` that URL with `{"operation_id":"<new UUID>","expected_hold_version":0,"expected_investigation_version":1,"held":true}`. Use the investigation version from the GET if the case has changed. Expect HTTP 200 and hold revision 1. Keep the original request body and operation ID for reconciliation. A new operation requesting the already-active state returns HTTP 409.
3. In **Incidents**, resolve the case with a synthetic rationale, reopen it, then resolve it again. Read the hold after each transition. It stays active, the reopened case has no closure time, and the resolved case has a closure time but no age basis. Attempt release with the original investigation version. Expect HTTP 409 with `version_conflict`.
4. Refresh the hold, then `PATCH` with a fresh operation ID, the returned `hold_version` and `investigation_version` as the expected versions, and `held: false`. Expect HTTP 200 and hold revision 2. The resolved case's age basis starts at release. Add a synthetic note and confirm the age basis advances to the later case update. Replay the original hold request exactly, then `GET /api/v1/incidents/{incident_id}/retention-hold/operations/{operation_id}?kind=manual` with its operation ID. Both return the original hold receipt and the current state stays released. Check **Audit** for the two `incident.retention_hold_changed` entries.
5. Repeat the hold with an existing network or sensor investigation from the [reviewed scenarios](#reviewed-ingestion-and-replay), using its matching `kind` and current investigation version. Verify a mismatched kind or wrong case receipt returns HTTP 404. Analyst and viewer receive HTTP 403. The disposable API fixture provisions a second tenant and verifies that even its admin receives HTTP 404 for the first tenant's case and receipt. It also verifies missing CSRF, concurrent retry and failed audit or commit rollback. Version 6 recovery verifies exact hold history. Downgrade refuses after either a hold revision or its audit has been recorded. [Original API evidence](150-investigation-retention-holds.md) · [Restore evidence](151-investigation-hold-recovery.md)

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e investigation-holds.spec.ts
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_investigation_holds.py
```

**Retirement dashboard on the schema 0030 branch.** In a disposable lab, sign in as administrator. In **Settings** open **Closed investigation retention**, choose **Edit investigation policy**, set the period to one day, review the rationale and approve. Under **Incidents**, filter to **Manual** and select a closed, unheld fictional investigation whose age basis is at least one day old. Choose **Review investigation retirement**, then **Review content removal**. Check the case and operation references, the versions and which content will be removed. Escape cancels. To exercise permanent removal on the disposable case, reopen the dialog, check the consent and choose **Retire content**. Save its references. In **Settings**, expand **Find a retirement receipt** and enter its type, investigation reference and operation reference. The original receipt remains available after the case disappears. A held case shows **Protected by an active hold**. Analyst and viewer accounts cannot approve retirement. [Dashboard evidence](160-investigation-retirement-dashboard.md)

The following command prepares independent, historical desktop and mobile cases. Run it once per fresh harness invocation so each viewport can retire its own case. It exercises an undelivered write, fresh consent for the exact retry and receipt recovery after a committed write loses its response.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios retention.spec.ts --grep "reviews the closed investigation period"
```

**Remaining MG-066 lifecycles.** Holds record protection and an age basis, and restores verify each decision exactly. On the schema 0030 retirement branch with the disposable test database configured, run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_investigation_recovery.py`. Expect fifteen passing cases on the format 8 candidate. The three additional cases verify a missing witness, changed valid witness facts and loss of an earlier snapshot while the latest snapshot remains readable. [Exact window recovery](175-retired-window-evidence-recovery.md) The suite retires synthetic manual, network and sensor investigations, verifies a restore, and rejects older snapshots or unreadable original evidence. The four original-match regressions compare the investigator evidence endpoint with recovery capture and both verifiers. [Checkpoint162](162-retirement-network-evidence-recovery.md) Run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_investigation_erasure.py` to exercise the approval and receipt API, including response loss, rate limits and tenant isolation. Expect seven passes. The connected browser exercise above covers the dashboard. [Approval and receipt API](159-investigation-retirement-api.md) [Investigation retirement recovery](158-investigation-retirement-recovery.md) Other classes include positive evidence and witnesses, notes and operation receipts, baselines and mappings, inventory and source identity, and audit history. Future acceptance needs an explicit per-entity policy and authority, time/hold boundary cases, preservation of linked evidence and history, and recovery that detects any missing deletion receipt or reintroduced retired data as applicable. Encrypted backups, downloaded CSVs and delivered copies need separate custody and retention checks. [Lifecycle plan](mg066-retention-plan.md) · [Implementation state](implementation-state.md)

**Positive evidence policy on the schema 0033 candidate.** In a disposable lab, open **Settings > Positive evidence retention**. Verify **Disabled**, then choose **Edit positive evidence policy**. Set a reviewed duration, enter a synthetic rationale and approve through the existing confirmation dialog. Verify the policy version advances once and the displayed period matches. Check a retained-evidence source under **Synthetic source review**. Its existing cleanup remains unavailable. Disable the positive period and verify the other policy values keep their previous settings. [Policy evidence](177-positive-evidence-retention-period.md)

**Positive evidence timing.** Expand the selected source's dependency review after approving a period. With an active investigation the pane should report the dependency. Switching the policy back to disabled refreshes the open pane. To exercise the exact deadline, retained facts and later-source controls, run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_positive_evidence_timing.py` in the disposable PostgreSQL environment. [Timing evidence](178-positive-evidence-retention-timing.md)

**Exact positive evidence review.** The timing tests verify a stable digest on repeated reads of verified facts. They also verify that two receipts recorded with the same server clock cause distinct review digests while displaying the same deadline. A blocked review exposes no digest. [Review binding](179-positive-evidence-review-binding.md)

**Positive-evidence approval storage on schema 0034.** Run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_positive_expiry_storage.py` in the disposable PostgreSQL lab. Verify the prior-schema round trip, exact approval references, and recovery refusal of approval history that format 8 cannot verify. The administrator workflow is still pending. [Storage evidence](180-positive-evidence-expiry-storage.md)

**Network grouping after positive expiry.** Use `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_positive_expiry_grouping.py` in the disposable PostgreSQL lab. The test seeds a closed grouping and sends two deliberate new reviewed sources plus duplicate batches. Verify one fresh active incident, exact old evidence, and rollback refusal for an approved grouping. No corresponding administration operation is exposed yet. [Grouping evidence](181-positive-expiry-network-grouping.md)

**Atomic positive-evidence approval.** Run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_positive_expiry_approval.py` in the disposable PostgreSQL lab. The service uses a real administrator session, commits the exact audit and fences, and rejects stale reviews, foreign authority and overlapping approval. The test checks normal data and machine reads after approval. There is no operator approval route at this checkpoint. [Approval evidence](182-positive-expiry-approval-and-fences.md)

**Administrator positive-evidence expiry.** In a disposable browser lab, select the failures fixture in **Settings > Synthetic source review** and expand **Positive evidence dependencies**. An elapsed period and a completed dependency review expose **Review evidence expiry**. Confirm the exact scope before submitting. After an interrupted response, use **Refresh and review** to read the receipt without submitting again. Reload, reselect the original source, and verify the same operation reference. The original replay is fenced and evidence rows are retained for recovery. For the rollback-only erasure rehearsal, run `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_positive_erasure_plan.py` with the disposable PostgreSQL service. [Checkpoint185](185-positive-erasure-plan.md) [Checkpoint184](184-positive-expiry-settings.md)

Run each browser project in its own disposable lab so the first approval leaves the other project a fresh scope.

~~~powershell
.venv/Scripts/python.exe -m scripts.app_e2e --positive-expiry-scenarios tests/app/retention.spec.ts --grep 'administrator recovers the exact positive evidence expiry receipt' --project desktop
.venv/Scripts/python.exe -m scripts.app_e2e --positive-expiry-scenarios tests/app/retention.spec.ts --grep 'administrator recovers the exact positive evidence expiry receipt' --project mobile
~~~

On the schema 0037 candidate, expand **Evidence removal** within the verified positive expiry receipt. Use **Review evidence removal** to inspect the ordered phase counts, then confirm permanent removal separately. A lost response can be reconciled through **Refresh and review**. Reopen the same expiry after reloading to compare its operation reference and progress. In the isolated test harness the browser can verify approval without starting a separate worker. The PostgreSQL API suite advances the operation through all phases and verifies exact completed counts. [Checkpoint190](190-positive-erasure-settings.md)

### Recovery rehearsal

The combined schema 0030-to-0037 clone rehearsal verifies empty rollback, refusal after approved history, an encrypted format 11 partial restore and completion from the exact restored cursor. Use the approved shared demo on schema 0030 for its existing workflows. The new retention workflow remains in the isolated candidate until protected promotion. [Checkpoint191](191-combined-retention-upgrade-rehearsal.md)

The schema 0035 candidate captures format 9 for positive expiry approvals and replay fences. Check the exact current approval and reject a pre-approval candidate with the trusted new record. [Positive expiry recovery](183-positive-expiry-recovery.md) Use a trusted direct reference or format 8 or later when checking exact NET-003 snapshot and witness history. Keep format 7 records for the scope they originally verified. The shared schema 0030 demo uses its previously approved release. [Format 8 evidence](175-retired-window-evidence-recovery.md)

For the schema 0030 retirement upgrade, restore the archived schema 0027 snapshot onto the test service, compare the historical rows and indexes, and upgrade the clone. Verify empty rollback before making a policy decision. After approving retirement on the clone, take a second archive and restore it into a different database. Verify the format 7 recovery record, the original receipt and the missing case there. The pre-approval clone must fail comparison with the trusted new record. [Checkpoint161](161-investigation-retirement-upgrade-rehearsal.md)

Use owned synthetic clones and adapt the private archive procedure in the [backup and restore runbook](63-local-backup-and-restore.md) to the disposable source and current schema0030. Keep each reference/candidate offline from app writers, restore separately, check schema, exact rows, audit and role authority, and exercise a corrupted archive and failed restore. Verify a post-approval partial purge resumes the same authorized run after restoration. An older snapshot can pass database integrity checks while missing a retention fence, a browser-session cleanup receipt, a credential proof erasure, heartbeat diagnostic erasure, saved-filter cleanup receipt or investigation hold decision. Compare to a trusted current reference or separately authenticated captured record before any cutover. Follow the runbook for supplying loopback DSNs and a private record path through the operator environment without revealing values.

```powershell
.venv/Scripts/python.exe -m scripts.check_retention_recovery
.venv/Scripts/python.exe -m scripts.check_retention_recovery capture-record
.venv/Scripts/python.exe -m scripts.check_retention_recovery check-record
```

The first command uses `MEDIGUARD_RECOVERY_REFERENCE_URL` and `MEDIGUARD_RECOVERY_CANDIDATE_URL`. Capture uses the reference URL and `MEDIGUARD_RECOVERY_RECORD_PATH`. Checking against a file uses the candidate URL, record path and `MEDIGUARD_RECOVERY_RECORD_SHA256` from an independently trusted handoff. Expect a missing or altered fence, receipt, marker or incorrect fingerprint to fail closed. Version 5 also verifies the owner-bound saved-filter approvals, exact marker membership and continued absence of the erased filters. Prior records have the compatibility limits described in the runbook. When approval postdates the base backup, the WAL rehearsal must reject base-only recovery and an incomplete archive, then accept the covered recovery point with the primary offline. Managed off-host recovery still needs independent archive custody, key recovery, named operators and an exercised RPO/RTO. [Source WAL rehearsal](128-retention-wal-recovery.md) · [Session receipt recovery](131-browser-session-receipt-recovery.md) · [Credential proof recovery](135-revoked-sensor-proof-recovery.md) · [Heartbeat WAL restore](141-heartbeat-diagnostic-recovery.md) · [Saved-filter WAL restore](146-saved-filter-recovery.md) · [Deployment rehearsal](124-source-retention-deployment-rehearsal.md) · [Coverage](126-retention-recovery-coverage.md) · [Portable record](127-retention-recovery-record.md)

[Operator CLI coverage](../tests/test_retention_recovery_cli.py) · [Portable record coverage](../tests/test_retention_recovery_record.py) · [PostgreSQL recovery coverage](../tests/integration/test_retention_recovery.py) · [Heartbeat recovery coverage](../tests/integration/test_heartbeat_recovery.py)

### Adapters and approved SIEM fixture

**MG-083.** There is no adapter screen. Run `.venv/Scripts/python.exe -m pytest apps/api/tests/adapters/test_metadata_adapter.py` in the locked workspace. Compare the allowlisted facts, time representation and deterministic output to the pinned OCSF 1.6.0 and ECS 9.2.0 contract/schema tests. Bad metadata must fail without disclosure. [Local adapter](105-ocsf-ecs-integration.md)

**MG-084.** From the locked workspace an operator can run `.venv/Scripts/python.exe -m scripts.siem_demo --help` and `.venv/Scripts/python.exe -m pytest tests/siem`. Expect help without private destination setup and tests of a mocked receiver and rejected CLI inputs. Keep the sender inactive outside these commands. The prior authorized fixture-only loopback run required a pinned TLS receiver and a privately provisioned CA and scoped key. Acceptance recorded first create (201), exact readback, duplicate create (409) reconciled as the existing exact document, one indexed document and bounded private receipts. Negative cases cover wrong CA, denied keys and invalid input disclosure. General stored application-data delivery requires explicit destination authorization, a qualified receiver image and downstream consumer acceptance. The receiver image security gate failed. [Mocked sender](../tests/siem/test_demo.py) · [Disclosure boundary](../tests/siem/test_disclosure_boundary.py) · [Local receiver evidence](112-local-siem-receiver.md) · [Application export proposal](mg084-application-export-plan.md)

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
| Local operational visibility | In the lab compare **Sensors** contact and diagnostics with worker progress and the synthetic source's completion after a healthy run and the owned outage tests. Check that errors stay bounded and logs omit credentials, headers and payloads. Extended metrics, alerting and on-call acceptance remain gated under MG-093/099. [Observability checks](16-operations-observability.md) |
| Real API/worker/DB recovery | Use the targeted process and database commands below. Database outage tests require host Docker and the pinned PostgreSQL image. They create/fault only owned containers; expect zero partial admission and original-batch recovery. [Process recovery](70-api-worker-process-recovery.md) · [Database recovery](74-inflight-postgresql-recovery.md) · [Prolonged outage](101-prolonged-postgresql-outage.md) |
| Capacity and real disk full | Use the exact [owned-DB capacity recipe](65-synthetic-pipeline-capacity.md#repeat-the-qualified-profile-from-windows) and `infra/docker/capacity.Dockerfile`. It uses the pinned Linux image and bounded 4 MiB spool tmpfs. The volume branch runs two legacy and two configured 1,000-record repetitions. Each must preserve replay and exact rule outcomes, reach at least 20 records/s and keep its maximum conservative post-commit alert latency at or below 5 s. Record environment and latency distribution. Expect two separate disk-full/recovery cases. Avoid concurrent heavy runs. [Volume measurements](174-connection-volume-capacity.md) |
| Zeek native header-only | `.venv/Scripts/python.exe scripts/mg.py zeek-verify`. Requires approved pinned image and Docker. Verifies fixed header-only synthetic input and metadata parity. `zeek-replay` is an alias for this check. |
| Secret/dependency scans | Use the commands below. Run the full source scanner in Linux CI or an equivalent compatible checkout if Windows reports WinError 206 from the scanner's argument list. Dependency advisory services require connectivity. Review any findings, and keep reports private when they contain environment details. |
| Image scan/SBOM and release | Follow [quality gates](26-ci-cd-and-quality-gates.md), [runtime SBOM checkpoint](94-reviewed-runtime-input-sbom.md), [PostgreSQL assessment](102-postgresql-security-update.md) and [SIEM image assessment](112-local-siem-receiver.md#final-imagesecurity-assessment-and-remaining-gate). Bind scan database, exact image digest and SBOM to the build and retain failure evidence. |

Use the [dependency-ordered checkpoints](28-implementation-roadmap.md#dependency-ordered-checkpoints) for release sign-off. CP9 requires complete P0 evidence, including a repeated 1,000-event run, a measured restore, scans and SBOM. CP10 and CP11 add the retained P1/P2 feature and approval checks in the coverage matrix.

Targeted commands use the same separate test DB as the required backend gate. The browser scenario commands share port 3100, so run them in sequence. Specs under `tests/app` are the exact UI sequences for the covered features. Select any spec with the same harness entry point.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/analyst.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/inventory.spec.ts tests/app/identity.spec.ts tests/app/sensors.spec.ts tests/app/baselines.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/users.spec.ts tests/app/session-visibility.spec.ts tests/app/audit.spec.ts tests/app/settings.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e tests/app/csv.spec.ts tests/app/saved-filters.spec.ts
.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts tests/app/saved-filter-retention.spec.ts
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_app_scenarios.py tests/integration/test_forwarder_tcp.py tests/integration/test_detection_worker.py tests/integration/test_failure_windows.py tests/integration/test_sensor_gaps.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_auth_boundaries.py tests/integration/test_investigation_workflow.py tests/integration/test_evidence_bundle.py tests/integration/test_assistance_api.py tests/integration/test_exports.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_retention_api.py tests/integration/test_retention_purge.py tests/integration/test_session_retention.py tests/integration/test_credential_retention.py tests/integration/test_credential_recovery.py tests/integration/test_heartbeat_retention.py tests/integration/test_heartbeat_recovery.py tests/integration/test_rate_bucket_retention.py tests/integration/test_retention_recovery.py tests/test_retention_recovery_cli.py tests/test_retention_recovery_record.py
.venv/Scripts/python.exe -m pytest --require-postgres tests/integration/test_saved_filter_retention.py tests/integration/test_saved_filter_recovery.py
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

### Schema0027 developer verification

The local developer app runs `0027_investigation_holds`. All 13 doctor checks passed. The protected migration preserved 60 tables, 584 rows and 213 indexes. Three roles on desktop and mobile inspected all three investigation kinds. Administrator review, keyboard focus, viewport and Axe checks passed. Browser inspection sent zero business mutations, and version 6 recovery verified audit continuity and zero hold revisions. The linked checkpoints record approved writes and failure recovery in a disposable lab. [Promotion](154-investigation-hold-local-promotion.md) · [Browser lab](152-investigation-hold-ui.md) · [Physical WAL restore](151-investigation-hold-recovery.md)

### Earlier schema0026 developer verification

The [schema0026 promotion](149-saved-filter-retention-local-promotion.md) passed all 13 readiness checks and the live role, focus, viewport and Axe checks on desktop and mobile. It left the personal period disabled for every owner. Browser inspection sent zero retention mutations and the version 5 verification passed afterward. The 42-case disposable browser suite, six-case final owner rerun and the production build are recorded in [checkpoint147](147-saved-filter-retention-ui.md).

### Guide verification on 19 November 2026, schemas 0026 and 0027

The main commands used `e76f9ea` and the existing developer and disposable services. The hold tests ran from a temporary archive of `843b44b` with pinned Python dependencies. The test process loaded the API from the archive, confirmed migration head `0027_investigation_holds` and used schemas it owned in the isolated test database.

- `.venv/Scripts/python.exe scripts/doctor.py --services` passed all 13 checks. The developer loopback endpoints `/health/live`, `/health/ready` and the dashboard on port 3001 returned HTTP 200. `.venv/Scripts/python.exe -m alembic -c apps/api/alembic.ini heads` reported `0026_saved_filter_retention` on main.
- `.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_schema_health.py tests/integration/test_saved_filter_retention.py tests/integration/test_saved_filter_recovery.py tests/integration/test_auth_boundaries.py` passed 36 tests.
- `.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios tests/app/saved-filter-retention.spec.ts tests/app/analyst.spec.ts --project desktop --grep 'viewer approves one private batch|viewer reviews actual overview|admin completes a manual human investigation|local assistance requires edited source review'` passed four Chromium cases. The harness reported 15 admissions, 15 duplicates, six completed sources and cleanup of owned resources.
- `pnpm api:check` passed OpenAPI and all 90 browser operations. The pnpm launcher warned that its own Node runtime was 22.16.0. The pinned project Node passed the doctor check.
- `.venv/Scripts/python.exe -m pytest -q apps/api/tests/adapters/test_metadata_adapter.py tests/siem` passed 158 tests. `.venv/Scripts/python.exe -m mediguard_forwarder --help` and `.venv/Scripts/python.exe -m scripts.siem_demo --help` both returned usage. The SIEM tests used mocked transport.
- `.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_investigation_holds.py` passed eight tests on the pinned schema 0027 branch source. The API fixture exercised role and tenant denial, exact replay, rollback and the recovery refusal. That run covered the initial hold API on the isolated branch.
- Documentation validation checked local links and anchors, API method/path pairs against the two pinned contracts, command paths and coverage of the 24 retained roadmap entries and all 35 FR/NFR IDs. `git diff --check` passed.

This run reused installed dependencies and healthy services. Fresh installation, Docker recreation, a physical WAL/restore rehearsal, full mobile/backend/capacity suites, supply chain scans and external enablement remain outside this run. The linked checkpoints contain earlier evidence where applicable.

### Earlier schema 0025 guide verification on 19 November 2026

Source baseline `52a5014` on `main`, with migration head `0025_heartbeat_retention`. Inspected the checkout's migration, Compose files, locked manifests, checked OpenAPI, browser configuration and specs, integration fixtures and operator CLIs. The live environment was used for readiness inspection. Browser and API tests used disposable schemas in the existing test service with external AI and SIEM delivery disabled.

- `.venv/Scripts/python.exe scripts/doctor.py --services` passed all 13 checks; the developer Compose database reported healthy. Python reported 3.13.18 and `pnpm exec node --version` reported 24.22.2. CLI help matched the documented local tasks, reviewed forwarder and SIEM help entry points.
- `pnpm api:check` passed OpenAPI drift and the 85-operation browser contract check. The pnpm launcher reported an engine warning for its Node 22 runtime.
- `.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts tests/app/analyst.spec.ts --project desktop --grep 'historical heartbeat diagnostics|viewer reviews actual overview|admin completes a manual human investigation|local assistance requires edited source review'` passed all four selected Chromium cases on retry. The harness recorded 15 admitted events, 15 duplicate outcomes, six completed sources and cleanup of owned resources. The first attempt encountered an occupied port 3100 and cleaned up before running any browser assertions.
- `.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_heartbeat_retention.py tests/integration/test_rate_bucket_retention.py tests/test_retention_recovery_record.py apps/api/tests/adapters/test_metadata_adapter.py tests/siem` passed all 192 selected cases, covering the current retention increments, portable record checks, adapter mappings and mocked SIEM transport.
- `.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_app_scenarios.py tests/integration/test_auth_boundaries.py tests/integration/test_investigation_workflow.py tests/integration/test_assistance_api.py` passed all 68 selected cases for reviewed scenarios, authorization, human investigation and provider-disabled or mocked assistance.
- Documentation validation checked 206 links and anchors, 33 HTTP method and route references, 61 command and configuration paths, 82 named roadmap issue IDs and OD-005. `git diff --check` passed.

Fresh dependency installation, Docker recreation, physical backup/WAL recovery, full mobile and capacity suites, advisory/image scans and external enablement were outside this verification run. The prior checkpoint evidence below records results for the respective source versions and environments.

### Earlier guide and promotion evidence

The developer checkout started at `d69f97bf8d9ce8a16618e53d1df1d43d85d0386f` on `main`, with schema `0023_browser_session_retention`. The [schema0024 promotion](138-revoked-sensor-proof-local-promotion.md) advanced the developer app to `dc6f42f` and left sensor proof retention disabled. The promotion passed all 13 readiness checks and live desktop and mobile checks. The [isolated candidate](136-revoked-sensor-proof-settings.md) passed 32 Settings and retention browser cases and verified credential cleanup and receipt reconciliation. The [schema0025 promotion](144-heartbeat-diagnostic-local-promotion.md) advanced the developer app to `1784eec`. It passed all 13 readiness checks, live desktop and mobile inspection, and version 4 recovery coverage. The isolated Settings and retention suite passed 34 browser cases. The results below describe the earlier guide validation on schema0023.

- `.venv/Scripts/python.exe scripts/doctor.py --services` passed all 13 checks. Direct loopback probes returned 200 for both API health paths and the dashboard root, and 401 for signed-out proxied `/api/v1/auth/me` and `/api/v1/events`. The dashboard root is the sign-in entry point. The CLI help for `scripts/mg.py` and `mediguard_forwarder` matched the documented task and fixture entry points.
- `pnpm api:check` passed OpenAPI and generated browser contract checks with 79 browser operations. `pnpm test:client` passed 344 tests with zero failures or skips. `pnpm exec node --version` returned the pinned v24.22.2 despite the pnpm launcher's Node 22 engine warning.
- `.venv/Scripts/python.exe -m scripts.app_e2e tests/app/analyst.spec.ts --project desktop --grep 'viewer reviews actual overview|admin completes a manual human investigation|local assistance requires edited source review'` passed all 3 selected cases. The lab admitted 11 synthetic events, observed 11 duplicate outcomes and completed 2 sources.
- `.venv/Scripts/python.exe -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts` passed all 10 desktop/mobile cases. The lab admitted 15 synthetic events, observed 15 duplicate outcomes and completed 6 sources. Both browser runs reported owned schema and account cleanup.
- `.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_app_scenarios.py tests/integration/test_forwarder_tcp.py tests/integration/test_auth_boundaries.py tests/integration/test_session_retention.py tests/test_retention_recovery_cli.py` passed all 41 selected cases in 11 minutes 21 seconds. The selection covers scenario rules, TCP replay/restart, browser authority boundaries, expired session cleanup and recovery CLI validation using test fixtures.
- Documentation checks validated repository links and anchors, local command paths, package and task names, and HTTP methods and routes against the checked contract. The coverage matrix was checked against all 23 functional and 12 non-functional requirements, 82 named roadmap issues and optional QNX decision OD-005. `git diff --check` passed.

The initial guide validation used anonymous health and auth-denial requests on the developer app and authenticated checks in the isolated lab. The later promotion used live administrator and viewer sign-in for read-only retention inspection. Fresh installation, Docker reinstall, image scans and backup/WAL rehearsals rely on the linked checkpoints. The live schema 0023 cutover recorded disabled session cleanup, viewer denial, keyboard focus and zero Axe violations. [Local promotion](133-browser-session-retention-local-promotion.md) · [Isolated Settings](130-browser-session-retention-settings.md) · [Receipt recovery](131-browser-session-receipt-recovery.md)

Earlier checkout evidence:

- The first guide pass at `09dd297` recorded 342 client passes, 22 recovery/CLI/record passes, 8 retention browser passes and 10 selected analyst browser passes. It also recorded a transient mobile proxy `EADDRINUSE` diagnostic with all selected assertions passing and a Windows full secret scan blocked by the argument-length limit (WinError 206).
- [Checkpoint 117](117-source-expiry-machine-guards.md) records 1,946 passing native functional cases on the earlier main source, with four capacity cases deselected. [Checkpoint 125](125-source-retention-local-promotion.md) records developer schema 0022, an exact owned restore of 52 tables and 538 rows, a default-disabled administrator view, viewer denial and the final developer readiness checks. This guide did not change the developer retention policy or inspect private credentials.
- [Checkpoint 127](127-retention-recovery-record.md) records 30 passing scoped native cases and a separate physical-archive replay using the portable record. [Checkpoint 102](102-postgresql-security-update.md) records a passing isolated 21-case resource gate and a prior shared capacity failure. [Checkpoint 101](101-prolonged-postgresql-outage.md) records eight owned DB outage cases. Broader MG-099 qualification remains open.
- [Checkpoint 109](109-assistance-review-ui.md) records the staged assistance/browser acceptance and scoped corrections. Provider review and live conformance are pending MG-075. [Checkpoint 105](105-ocsf-ecs-integration.md) records local adapter tests. [Checkpoint 112](112-local-siem-receiver.md) records successful approved fixture delivery and a failed receiver image gate with 16 HIGH/12 MEDIUM findings. [Checkpoint 113](113-siem-guava-remediation-candidate.md) records a rejected library replacement. MG-084 general application delivery and MG-111 remediation remain open.
- **Failed/open release gates.** Zeek MG-107 and PostgreSQL MG-109 still have recorded image findings. [Header-only Zeek evidence](41-zeek-header-verification.md) is scoped. The payload-sentinel request was rejected by automatic approval review and was never run. Live/PCAP readiness remains gated. Fresh-machine/remote CI, independent release and full retained P1/P2 acceptance remain unverified. [Implementation state](implementation-state.md) · [Release criteria](17-deployment-and-release.md)

### Configuration revision retention

On the isolated schema 0038 lab, an administrator can open **Settings > Configuration revision retention**. Approve a period and then open an individual baseline or mapping revision from **Devices**. The newest effective revision shows **Awaiting effective supersession**. For a superseded revision, read the UTC age basis and period deadline alongside any retained evidence and replay dependencies. To verify the exact cutoff and a protected schema round trip, use the two configuration-retention integration suites with required PostgreSQL. To exercise review, approval and disablement on desktop and mobile, run the connected browser case `administrator approves a configuration period and reads it in revision history` in `tests/app/retention.spec.ts`. [Checkpoint193](193-configuration-retention-timing.md)

The exact binding test changes a baseline entry without changing its count and confirms that the fingerprint changes. It also checks the deadline, unchanged catalogue ordering, a missing baseline entry, and refusal to issue a fingerprint when an approved fixture overlaps the original window. The administrator browser test rejects a well-formed fingerprint attached to a disabled revision review before it accepts the live response. [Checkpoint194](194-configuration-retention-review-binding.md)

On isolated schema 0039, the required PostgreSQL suite in tests/integration/test_configuration_retention_approval.py exercises exact administrator consent and receipt readback, a concurrent conflicting approval, a database commit failure and refused recovery of unqualified approval history. Keep the operation reference for a repeat read. The elapsed review and recorded receipt authorize no worker action. Dashboard confirmation follows verified recovery. [Checkpoint195](195-configuration-retention-approval.md)

Configuration recovery uses the required PostgreSQL suite in tests/integration/test_configuration_approval_recovery.py. Compare a pre-approval and approved schema 0039 snapshot through direct verification and an independently trusted portable record. Expect a matching format 12 candidate to report its approval count and an older candidate to return missing_configuration_approval. A same-count publication, policy or successor change must fail. [Checkpoint196](196-configuration-approval-recovery.md)

On isolated schema 0039, run the inventory browser tests with
`--configuration-retention-scenarios` to exercise approval for both baseline and
mapping revisions. In **Devices**, open the viewport's fictional device and the
superseded revision, then choose **Review retention approval**. Verify the
revision, operation, policy and deadline before checking consent. After the
test drops the mapping response, choose **Refresh and review**. Confirm the
same receipt appears with a single submitted operation, including after reload.
[Checkpoint197](197-configuration-retention-dashboard.md)

On isolated schema 0039, the administrator API can read
`GET /api/v1/retention-configuration-approvals/{operation_id}/erasure` after
an exact approval. Expect the revision, policy, bounded peer and service
counts, optional half-open selection interval, and plan identifier. The same
review returns the same digest. Change the policy in the disposable lab and
expect HTTP 409 for the old plan while its approval receipt remains readable.
[Checkpoint198](198-configuration-erasure-plan.md)

On isolated schema 0040, the PostgreSQL erasure-storage suite creates
explicit synthetic erased markers in the disposable test schema. The
machine requests verify HTTP 410 for a source intersecting an erased
selection window. The end boundary and otherwise identical sources in a
different capture segment or tenant remain eligible. The tests exercise the
existing browser workflows for intact revisions and record the migration
and recovery boundaries. [Checkpoint199](199-configuration-erasure-storage.md)

In the owned schema 0040 test environment, the administrator can submit
`POST /api/v1/retention-configuration-approvals/{operation_id}/erasure` with
the preview digest, a fresh operation identifier and explicit confirmation.
Read that operation through
`GET /api/v1/retention-configuration-erasures/{operation_id}`. The
PostgreSQL suite exercises successful removal, rejected transactions, retry,
interrupted response and receipt verification. Use the application demo's
read-only review workflows for shared testing. [Checkpoint200](200-configuration-erasure-transaction.md)

The schema 0040 encrypted restore rehearsal compares pre-erasure and erased
archives through direct and portable recovery. The pre-erasure copy matches
format 12. Format 13 proves both erasure receipts and refuses the older copy
as missing erasure history. After restoring the matching copy, read the two
original approvals and erasure receipts and confirm a synthetic source
overlapping the restored mapping interval receives HTTP 410.
[Checkpoint201](201-configuration-erasure-recovery.md)

The owned configuration retention browser scenario verifies both kinds of
revision. Start from an applicable approval in **Devices**, open **Review
configuration removal**, review the counts and interval, then choose
**Confirm removal** and explicitly confirm the revision. For the interrupted
mapping response use **Refresh and review**. After reload, reopen the retained
header and choose **Review removal receipt**. Use the disposable test
workspace for mutations. [Checkpoint202](202-configuration-erasure-dashboard.md)

Open **Review device identity dependencies** on a device record in **Devices**. An archived device still shows retained references. In **Settings**, select a synthetic source and open **Review source identity dependencies**. Retained source receipts and event evidence remain visible when replay has closed. The review is read-only. [Checkpoint204](204-identity-retention-review.md)

In **Settings**, open **Identity retention periods**. Approve the archived-device and completed-source periods individually. Compare the timing in the corresponding device or source dependency review. For repeatable acceptance, use the disposable retention scenario with the administrator retention spec. [Checkpoint205](205-identity-retention-periods.md)

With an enabled identity period and a recorded age basis, the device or source dependency disclosure displays its **Review fingerprint** beside the current timing. Changing the reviewed policy or retained facts requires a fresh review. [Checkpoint206](206-identity-retention-review-binding.md)

Run the owned desktop and mobile approval journey with a configured dedicated test database.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e --identity-approval-scenarios identity-approval.spec.ts
```

The lab prepares a separately aged archived device and a verified completed synthetic source for each viewport. In the dependency review, choose **Review identity retention approval**, compare the fingerprint and operation ID, confirm the scope, and select **Record identity retention approval**. Compare the resulting receipt and reopen the same review after a reload. For the lost-response test, the real write commits before delivery is interrupted. Confirm that the browser recovers the same operation without another approval. Check that active devices and viewers cannot approve. [Checkpoint209](209-identity-retention-approval-dashboard.md)

Open **Review identity removal preview** under the current receipt. Check the plan fingerprint and named device fields. The source view retains the replay identity. The same owned desktop and mobile lab verifies both previews without an additional write. [Checkpoint210](210-identity-erasure-preview.md)

Use a fresh owned lab for the separate device removal workflow. Its aged archived-device fixtures are shared with the identity approval spec, so run the two specs in separate lab invocations.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e --identity-approval-scenarios device-erasure.spec.ts
```

Under the approved device preview, open **Review device removal**, verify the plan fingerprint and operation ID, and confirm the five reviewed fields. The result displays a verified receipt and a retained header. Reopening the retained device after load recovers the same receipt. The mobile case drops the original response after the real write and simulates one receipt 404. Reviewing the current device recovers the exact original receipt with one removal write in total. The viewer case verifies the masked retained header and receipt denial. [Checkpoint213](213-device-removal-dashboard.md)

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
| Test harness cannot connect/start | Verify the separate PostgreSQL service and test authority, pinned Python/pnpm/Chromium and free port 3100. If the port is busy, wait for the other test to finish or run in the disposable workstation. The app harness expects to start its own web server. A restricted shell may lack tool or ACL access even when HTTP is healthy. Compose/test ports must refer to owned services. Keep private ACLs in place and avoid printing configuration values. |

## Tester checklist

- [ ] Record Git revision, migration head, date, pinned runtime versions and planned [coverage matrix](#coverage-matrix) rows. Use reviewed synthetic metadata, keep external AI and SIEM delivery disabled and exclude private authentication material from evidence.
- [ ] On a fresh lab, install locked dependencies, start the pinned database, migrate, seed, repeat the seed and check all three app health probes. For Docker recreation, verify the volume/target choice and compare verified restoration to the backup point. [Setup and Docker recovery](#windows-setup)
- [ ] Check the signed-out root and read-only Overview and evidence drilldowns as viewer, analyst and administrator. Exercise empty, failed and delayed reads, keyboard focus, mobile layouts and safe rendering. [Navigation](#monitoring-navigation-and-accessibility)
- [ ] Check session restoration and logout. Create or change a secondary user and revoke its sessions. Exercise unauthorized roles, missing CSRF, foreign IDs/cursors and foreign parents. [Sign-in and authorization](#sign-in-and-user-administration) · [API checks](#api-checks)
- [ ] Register, edit and archive a fictional device and create a capture segment. Publish, revise and retire a static mapping. Verify segment and source-time attribution, ambiguous/unknown identity and retained links. [Inventory](#inventory-and-attribution)
- [ ] Register, rename, rotate and revoke a separate lab sensor. Verify one-time delivery, current and obsolete bearer behavior, and declared scope versus observed contact and diagnostics. [Sensors](#sensor-administration)
- [ ] Ingest the normal and anomaly fixtures. Check source and receive clocks, authenticated source identity, durable ACKs, completion and same-identity replay. Check safe rejection and recovery under interrupted work. [Ingestion](#reviewed-ingestion-and-replay)
- [ ] Verify NET-001, NET-002, NET-003 and SYS-001 with positive and control cases. Publish and retire a baseline and compare future matching with immutable original evidence. [Rules](#rule-checks) · [Baselines](#baselines)
- [ ] Review an automatic incident and exercise manual create, attach, assign, resolve and reopen. Save plain and reviewed Markdown notes, check history and reconcile an exact retry. [Investigations](#incidents-and-notes)
- [ ] Download and inspect a selected CSV. Save, apply, replace and delete a private saved filter. Check viewer restrictions, ownership, stale changes and a failed or cancelled download. [CSV and saved filters](#csv-and-saved-filters)
- [ ] Review cited evidence and explicitly save an edited local assistance draft. Verify cancel/denial and mocked response validation with provider access disabled. Track live provider qualification under MG-075. [Assistance](#investigation-assistance)
- [ ] Review known mutations in Audit and verify the local chain at its reported head. Test incomplete/invalid verification in the isolated suite. Change a disposable workspace label and verify role-specific settings and header readback. [Audit and settings](#audit-and-settings)
- [ ] Verify source eligibility, evidence pins, permanent fence, failed-run retry and completed worker purge. Exercise expired sessions, revoked sensor proofs, heartbeat diagnostics, private saved filters and rate-bucket cleanup. Check receipts, lost-response reconciliation, bounded counts and retained authority/evidence. [Retention](#retention-and-recovery)
- [ ] On the schema 0030 checkout, verify hold authority, closure and release timing, original receipts, and recovery refusal. Verify investigation retirement and recovery in the disposable lab. [Investigation holds](#investigation-holds)
- [ ] Rehearse an owned backup and restore and compare exact recovered facts. Check corrupt input, partial purge continuation and stale/missing recovery proof, including covered WAL recovery when approval is later than the base backup. Track managed recovery under MG-067/103. [Recovery](#recovery-rehearsal)
- [ ] Verify OCSF/ECS schema mappings and the mocked fixture sender with disclosure negatives. Track receiver qualification and approved application delivery under MG-084/111. [Adapters and SIEM](#adapters-and-approved-siem-fixture)
- [ ] Run the applicable backend, browser, contract, build, capacity, recovery, scan and SBOM checks. For each in-progress, pending or gated matrix row, record the locally verified increment and the unmet acceptance prerequisite. Record pass/fail/skip counts and clean only owned lab resources. [Automated checks](#automated-checks) · [Coverage matrix](#coverage-matrix) · [Open gates](#evidence-and-open-gates)

### Local connection-volume assistance

The opt-in volume browser command above also covers administrator/analyst preparation, exact original evidence opened from citations and preservation of the prepared explanation and human case. [Checkpoint169](169-cited-local-volume-assistance.md) records verification. Numeric byte facts stay in authorized original evidence, outside minimized assistance. Viewer bundle reads remain minimized; viewer assistance is denied. Local explanation works with AI off; NET-004 provider disclosure/conformance is separately gated under MG-075.

### Volume forwarder restart and replay

[Checkpoint170](170-volume-forwarder-acceptance.md) records the six TCP and three actual CLI recovery cases, including volume, under the existing disposable PostgreSQL setup. Run:

```powershell
.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_forwarder_tcp.py -k 'reviewed_forwarder_tcp_worker_restart or cli_process_crash_after_commit' --maxfail=1
```

The gate checks the original 500-byte limit, two matches, maximum exact counters, original configuration, source completion, private spool, withheld post-commit acknowledgement, competing-process refusal, original batch recovery and changed-UID rotation without duplicates. Native Windows private-file and process checks make this a longer gate. Physical restore, combined upgrade and shared promotion remain separate.

### Encrypted volume restore

[Checkpoint171](171-encrypted-volume-restore.md) applies the [existing encrypted backup procedure](63-local-backup-and-restore.md) to a disposable schema 0032 volume lab. Exact row digests, original/later limits, active human history, native retirement, direct/portable tamper rejection, restored administrator/analyst/viewer reads and pg_amcheck passed. The two databases were created and removed by that rehearsal only; the shared schema 0030 developer database is untouched. This is local logical restoration, with managed/off-host recovery and agreed RPO/RTO still pending.

### Protected connection-volume upgrade

[Checkpoint172](172-volume-upgrade-rehearsal.md) restores a read-only schema 0030 developer snapshot into a newly owned test database and verifies the combined upgrade to 0032. Original data, indexes, catalog and schema survive; early rollback matches the prior state. After approving a limit and explicitly disabling it on the clone, downgrade must refuse the immutable approval history and roll back every intermediate change. A second encrypted restore must preserve exact data, direct/portable checks, the rollback guard, indexes and role restrictions. This is an isolated rehearsal; shared promotion requires a fresh protected cutover.

### Audit epoch preview

Sign in as an administrator, open **Audit history**, then open **Preview an audit epoch**. Enter a whole number from 1 to 3650 days and select **Run read-only epoch preview**. Verify the UTC cutoff, check time and observed head. If an eligible prefix is shown, confirm that it ends before the displayed first too-recent sequence and review the linked history counts. A current synthetic lab can legitimately return an empty prefix. The read creates no audit event or policy change. Test verified, empty, incomplete and invalid results in the existing `audit.spec.ts`. [Checkpoint 214](214-audit-epoch-preview.md)

### Confirm and verify an audit epoch seal

Use a fresh isolated lab for each viewport because the tenant has one audit seal. The opt-in clock makes the existing synthetic audit entries eligible without altering their timestamps.

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e --audit-epoch-scenarios audit-epoch-seal.spec.ts --project desktop
.venv/Scripts/python.exe -m scripts.app_e2e --audit-epoch-scenarios audit-epoch-seal.spec.ts --project mobile
```

In Audit history as administrator, preview an age of one day. Select **Review audit epoch seal**, compare the displayed operation ID, original head and fingerprints, and confirm the exact prefix. Verify the receipt after reloading Audit history. The mobile flow tests loss of the committed response and the first receipt read, followed by manual read-only recovery. A viewer cannot access the receipt. [Checkpoint 216](216-audit-epoch-seal-dashboard.md)
