# c011 - Unified signal alert family and the DNS-001 move (F1b; ADR-0060)

Scope: every non-NET, non-SYS rule gets one path into the human workflow. DNS-001 is the first rule on it; the identity rules (F2) must follow the same path. See [ADR-0060](adr/ADR-0060-unified-signal-alerts.md) and the design in `docs/claude-plans/signal-alerts.md`.

## Built

- **Catalog.** `SPECS` is untouched and its digests are pinned as literals (`apps/api/tests/test_signal_catalog.py`). `SIGNAL_SPECS`, `CATALOG` and `RULE_FAMILY` sit beside it in `detection/rules.py`; the worker validates rule definitions against `CATALOG` and still dispatches by `SUPPORTED`, so DNS-001 has no `rule_tasks` row.
- **Migration `0047_signal_alerts`** (head was `0046_dns_observations`). Tables `signal_alerts`, `signal_alert_evidence`, `signal_incidents`, `signal_incident_alerts`; `investigation_handles.signal_id` and `manual_incident_alerts.signal_id` with real FKs and widened typed-parent checks; unique evidence-binding key on `dns_observations`; DNS-001 `rule_definitions` row and widened known-version CHECK. A per-rule `classification` CHECK pins DNS-001 to dns / device / low / evidence high / identity high. Data migration copies `dns_alerts` and `dns_alert_matches` with their UUIDs, adds one incident group and one registration snapshot per alert (current disposition, migration time, no invented history), then drops the two old tables. Downgrade copies back only when every row is DNS-001 with no receipt, history, note, hold, retirement, manual link, status change or assignee; otherwise it refuses.
- **Writer.** `signals/service.record_match` creates or extends the alert, adds a typed evidence row, groups into one automatic incident per subject bucket, registers it through `investigations/registry.register` and writes system audit rows (`alert.created`, `alert.evidence_added`, `incident.created`, `incident.alert_linked`) with resource types `signal_alert` and `signal_incident`. `dns/service.consequence` is now a thin caller.
- **Reads.** `kind=signal` in the unified alert and incident lists (a third and a fourth merge branch with the unchanged `(created_at, kind, id)` keyset), detail, evidence (`DnsEvidence`; names withheld for viewers), members, reverse membership, and the `DNS-001` rule filter, with device, severity, status and sensor filters on the signal branch.
- **Workflow.** Notes, history, assignment, status, reopen, retention hold and retirement accept `signal`; manual incidents attach signal alerts (`alert_kind=signal`) and filter on them; the retirement recovery check handles the kind.
- **Surfaces.** CSV export, saved filters (schema version 1, unchanged), dashboard totals (`signal` counts), the evidence bundle and the assistance draft (`SignalAlertFact`, no name or address, `evidence_names_excluded`), audit resource types, identity-retention dependency and commitment (signal rows replace the old DNS alert rows).
- **Removed.** `GET /api/v1/dns/alerts` and `/dns/alerts/{id}`, `DnsAlert`, `DnsAlertMatch`, the DNS-001 section of the DNS panel and its mount in Network events. Observation browsing, `observed_names`, settings and sensor opt-in stay.
- **Client and UI.** OpenAPI and client regenerated (113 operations, was 115). Alerts and incidents filters gain the Signal type and DNS-001; the alert record renders per-evidence-kind panels (DNS names as text inside `<bdi>`, withheld notice for viewers); the incident record, manual attach picker, retirement lookup and overview count accept `signal`. The changes are additive in the alert and incident components.

## Checks run

Sequential scoped runs against the test DB (port 55441):

- `pytest tests/integration/test_netsys_golden.py`: 3 passed (NET/SYS reads, evidence, snapshots, members, bundle, assistance, CSV and dashboard totals identical to the recording made on 0043; NET/SYS OpenAPI components pinned). Stable over repeated runs.
- `pytest tests/integration/test_dns_enrichment.py`: 44 passed (updated to the unified endpoints).
- `pytest tests/integration/test_signal_alerts.py`: 13 passed (unified lists and filters, viewer redaction, workflow, hold, manual attach, export, bundle, assistance, saved filter, dashboard, replay, buckets, foreign-tenant 404 on every resource, viewer 403, CSRF and Origin, DB constraints, retirement, migration round trip with IDs and audit chain, downgrade refusal).
- Combined run of retirement, erasure, recovery, identity-retention binding and review, schema health, assistance, browser wire contracts (every browser operation) and golden: 65 passed.
- Earlier run of reads, workflow, holds, exports, bundle, assistance, monitoring, saved filters, wire contracts, connection volume: 262 passed, 2 setup errors in assistance under load that pass when rerun alone, 1 wire-test expectation fixed.
- `test_foundation.py`: 15 passed; the 2 MG015 upgrade tests fail as on the base (baseline.md).
- `apps/api/tests` contract files 299 passed; ruff check and format, mypy (213 files), `pnpm typecheck`, `pnpm lint`, `pnpm format:check` clean; `pnpm test:client` 369 passed; OpenAPI and client regenerated (113 operations).
- Not run: `tests/app/dns.spec.ts` (updated, not executed), full pytest suite, `pnpm build`, dependency and secret scans. `test_openapi_contract` still fails as on the base (stale operation count).

## Not built (open)

- **Step 7, signal-evidence expiry.** No expiry markers on the signal tables, no `positive_evidence_expiry_observations` fences, no `positive_evidence.assess` walk over observation -> evidence -> alert -> signal incident, no recovery or offline-checker coverage. Intended consequence: `dns_observation_days` is stored and audited only; positive observations cannot be deleted (evidence FK is RESTRICT, tested) and accumulate, which is the fail-closed behavior chosen in ADR-0060.
- The backfill `initial_state` is the plain disposition (the `Disposition` schema rejects extra keys); the provenance label is the existing `registered_state` anchor plus the registration time, as for the earlier network and sensor backfills.
- Zeek DNS analyzer, SNI, live capture and payload remain gated.
