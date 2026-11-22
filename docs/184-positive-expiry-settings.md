# Checkpoint 184 - Administrator positive-evidence expiry and receipt recovery

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-004/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [Testing guide](e2e-testing-guide.md)

Settings exposes a separate confirmation after the server verifies that the current positive-evidence period elapsed for the full connected component. The review shows the selected source, original deadline, policy version and the exact source, alert and investigation counts. The administrator must consent to the reviewed scope. The client sends its operation ID, policy version and component digest. The server revalidates the original data under the tenant writer lock and commits approval, audit and replay fences in one transaction.

The approval route is POST /api/v1/retention-candidates/{source_id}/positive-evidence/expiry. Receipt readback is GET /api/v1/retention-positive-expiries/{operation_id}. Both use the existing administrator and request budgets. The receipt lookup uses same-tenant authority. Source eligibility publishes the recorded receipt ID for every approval member. The browser uses the original operation after a lost response and can find the same receipt after reload. The source fence closes replay and excludes the retired groups from new findings while the original evidence remains available for recovery.

## Verification

- The first focused test reproduced the missing approval route as HTTP 404. All 10 approval cases passed against the real isolated PostgreSQL service after implementation. These cover Origin and CSRF, missing or invalid consent, scoped receipt lookup, foreign and wrong-role authority, exact retry, and approval membership discoverability.
- The real wire gate passed for all 99 generated browser operations. All 358 client tests passed, including exact request consent and rejection of mismatched operation, actor, tenant, counts, digest and timing.
- Desktop and mobile each ran on a fresh owned synthetic schema. Each connected journey found the eligible source, tested keyboard focus and required consent, committed one approval, discarded its HTTP response and recovered the same receipt by readback and reload without a second mutation. Axe and viewport containment passed in each project. The runner cleaned up both owned schemas.
- The existing positive-evidence review and policy tests initially found the missing explanation that policy consent records a period. The amended wording retains that distinction. All four connected desktop/mobile regression cases passed on a fresh disposable lab. All eight reference mockup tests passed, covering light layout, keyboard interactions, responsiveness and accessible retention previews.
- All 147 additional PostgreSQL cases passed in 788.50 seconds. They cover the synthetic browser lab, retention policy and timing, storage, replay and read fences, concurrent reads, successor groups and positive-expiry recovery.
- Python lint and format, strict typing of 180 sources, dashboard lint and Prettier passed. Both generated contracts match the checked-in artifacts. The pinned dashboard production build and its TypeScript gate passed. The pinned offline API wheel and source archive matched all three changed runtime files and contained no private paths.
- The staged secret scan found zero findings across 28 paths, and all 21 added local Markdown links resolved.
- The shared developer demo at revision 73d00b4 returned HTTP 200 for the dashboard and API readiness.

## Next checkpoint

Continue MG-066 with bounded transactional evidence removal and exact direct and portable recovery proof across every authorized stage. Configuration, inventory/source identity and audit lifecycles are still required. MG-067/103 managed recovery and the protected shared deployment remain open. This isolated checkpoint uses schema 0035. The shared developer demo remains on its approved schema 0030.
