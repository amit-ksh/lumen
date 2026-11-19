# Checkpoint 142 - Heartbeat diagnostic retention in Settings

[MG-066](22-issue-backlog.md) and [NFR-011](02-requirements-and-acceptance.md). The isolated schema0025 candidate exposes the [heartbeat retention API](140-heartbeat-diagnostic-retention.md) and [recoverable evidence](141-heartbeat-diagnostic-recovery.md) in administrator Settings.

## Walkthrough

1. In the isolated synthetic lab, open **Settings**, then **Heartbeat diagnostic retention**. The period is disabled by default. Choose **Edit heartbeat diagnostic policy**, enter a whole number of days and an approval rationale, and review and approve the change. Other retention periods retain their own settings and share the next policy revision.
2. Read the eligibility cutoff and bounded count. **Refresh heartbeat preview** refreshes the policy and server evaluation. When an enabled policy and current preview agree and qualifying rows exist, choose **Review heartbeat diagnostic erasure**.
3. Note the approval reference and explicitly approve one batch. The server rechecks eligibility and clears diagnostic fields for up to 100 historical heartbeats. The receipt reports the actual count, cutoff, administrator and time. Current heartbeat diagnostics, the replay receipt and visibility evidence are preserved.
4. If the response is unconfirmed, choose **Refresh and review** to check the original reference. Reapprove that same operation only after checking its receipt and policy. A missing receipt and a superseding revision allow clearing an outdated review. After a full reload, choose **Find a heartbeat erasure receipt** with the known reference. A new batch requires a new approval.

The heartbeat panel reuses the existing administrator policy, consent and reconciliation interaction, with a distinct typed API operation and receipt class. The browser validates the tenant, expected count field, cutoff and approval identity before showing confirmation. The light prototype shows the disabled state and a 40px pulse Hugeicon. The browser lab creates its own aged heartbeat history through authenticated requests and the real visibility worker.

## Verification

- The 344-case typed client suite passed, including rejection of a receipt from a different retention class. Strict mypy passed across 171 files. The 85-operation contract, web lint and formatting checks passed.
- The four desktop and mobile prototype cases passed in 7.3 seconds. They checked the disabled state, 40px icon, Axe and viewport width using local synced assets and 16 Hugeicons.
- All 34 real Settings and retention browser cases passed in 2.4 minutes on desktop and mobile. They checked the new policy, role denial, own-period edits, explicit consent, a dropped request and a dropped committed response, the same-reference recovery path, durable lookup after reload, keyboard focus, Axe and narrow layout. The runner removed its owned resources.
- All 18 scoped PostgreSQL and harness cases passed in 83.62 seconds. The pinned Node 24.22.2 web production build passed. The API source and dependency locks were unchanged in this UI checkpoint.

## Next

[Checkpoint143](143-schema0025-cutover-rehearsal.md) verified the schema0025 migration against an exact backup restore. MG-066 continues with coordinated promotion and the heartbeat policy disabled. The shared developer app stays on schema0024 until that cutover. Other lifecycle classes and MG-067/103 managed off-host recovery remain open.
