# ADR-0060 - Unified "signal" alert family (DNS-001 now, identity rules later)

- Status - Accepted for F1b local implementation ([checkpoint c011](../c011-signal-alerts.md)). Supersedes the "outside the frozen `SPECS` catalog and outside `network_alerts`" paragraph of [ADR-0047](ADR-0047-synthetic-dns-enrichment.md). Extends [ADR-0028](ADR-0028-typed-investigation-evidence.md) and [ADR-0029](ADR-0029-human-investigation-workflow.md).
- Date - 2026-11-24.
- Related - ADR-0005 (deterministic detections), ADR-0021 (retention), ADR-0034 positive-evidence expiry lineage, ADR-0042 (evidence-grounded assistance).
- Design - `docs/claude-plans/signal-alerts.md`.

## Context

DNS-001 alerts landed in private tables (`dns_alerts`, `dns_alert_matches`) with their own read endpoints and panel. They are invisible to the unified alert and incident lists, to assignment, status, notes, holds, manual attachment, CSV export, the evidence bundle, the assistance draft and saved filters. F2 would repeat the problem for the identity-change rules. Every non-NET, non-SYS rule needs one path into the human workflow.

## Decision

1. **One more kind, `signal`.** SYS-001 keeps its tables and joins the workflow through `investigation_handles(tenant_id, kind, id)`. F1b adds exactly one more kind, `signal`, backed by generic tables. NET and SYS tables, queries, `SPECS` and their digests are not edited, so their behavior is provable as byte-identical.
2. **Generic tables** (migration `0047_signal_alerts`): `signal_alerts`, `signal_alert_evidence`, `signal_incidents`, `signal_incident_alerts`. `investigation_handles` gains `signal_id` with a real FK and a `kind='signal'` branch; `manual_incident_alerts` gains `signal_id` with a real FK and a typed-alert branch. Audit gains resource types `signal_alert` and `signal_incident`.
3. **Three separate confidence/severity fields stay separate.** `severity` is `low` or `medium` only (`high` needs an ADR), `evidence_confidence` is `high` or `medium`, `identity_confidence` is `high`, `medium`, `low` or `unknown`. A per-rule `classification` CHECK pins each rule's exact shape (DNS-001 is `dns` / `device` / `low` / evidence `high` / identity `high`), following the NET-004 precedent in migration 0032.
4. **Typed evidence.** `signal_alert_evidence` has one typed reference column per evidence kind. `dns_observation_id` exists now; F2 adds `identity_evaluation_id`. A `typed_ref` CHECK requires exactly the reference that matches `evidence_kind`. A composite FK to a new unique key on `dns_observations (tenant_id, id, device_id, rule_id, rule_version, eval_outcome)` lets evidence point only at a matched decision for the same subject. A unique key per `(tenant, evidence_kind, reference, rule)` makes replay idempotent. All FKs are `RESTRICT`.
5. **Grouping.** One signal incident per `(tenant, family, subject, bucket_at)` while no expiry marker is set (partial unique indexes per subject kind). Families never merge with each other or with NET.
6. **Catalog.** `SPECS` stays frozen. `SIGNAL_SPECS = (DNS_SPEC,)`, `CATALOG = (*SPECS, *SIGNAL_SPECS)` and a `RULE_FAMILY` map sit beside it, outside the spec JSON, so no digest changes. Migration 0044 inserts the DNS-001 `rule_definitions` row and widens the known-version CHECK. The worker still dispatches by `SUPPORTED`; DNS-001 has no `rule_tasks` row because it is evaluated in the ingest transaction. A test pins the `SPECS` digests as literals.
7. **DNS-001 data migration** (inside 0044). `dns_alerts` rows are copied into `signal_alerts` with the same UUIDs and `dns_alert_matches` into `signal_alert_evidence`; the audit chain is not rewritten (old rows keep `resource_type='dns_alert'`). Each migrated alert gets one `signal_incidents` row and an `investigation_handles` row whose `initial_state` is the current disposition and whose `registered_at` is the migration time, exactly like the earlier network and sensor backfills. No creation history, note or actor is invented. Then `dns_alerts` and `dns_alert_matches` are dropped; `dns_observations` stays. Downgrade copies back only when every signal row is DNS-001 with no human activity, links, holds, retirements or expiry markers; otherwise it refuses.
8. **Writers.** `dns/service.consequence` writes `signal_*` rows and registers incidents through `registry.register`. It uses the ordinary system audit actions `alert.created`, `alert.evidence_added`, `incident.created` and `incident.alert_linked` with the new resource types.
9. **Reads and API.** `kind` becomes `network|sensor|signal` (alerts) and `network|sensor|manual|signal` (incidents); the `Rule` enum gains `DNS-001`. The list merge gains a branch (3 for alerts, 4 for incidents) with the unchanged `(created_at, kind, id)` keyset. New `SignalAlertView` and `SignalIncidentView` keep the three fields separate and declare `time_basis=source_event_time`. Evidence is a discriminated union item `DnsEvidence`. Viewers see `names_withheld: true` and no name; analysts and administrators see the normalized reserved name, rendered as text. The evidence bundle and the assistance draft carry `SignalAlertFact`, which contains no name and no address.
10. **Removed.** `GET /api/v1/dns/alerts` and `/dns/alerts/{id}` and the DNS-001 section of the DNS panel are removed. Observation browsing, `observed_names`, settings and sensor opt-in stay.
11. **Retention.** Positive DNS observations can never be deleted by the `dns_observation_days` period: the FK from evidence is `RESTRICT` and any purge must add a `NOT EXISTS` over `signal_alert_evidence`. Signal expiry, fences and recovery are specified in the design; where the checkpoint says they are not built, the purge stays fail-closed and positive observations simply accumulate.

## Boundaries kept

- Alerts are investigative signals, not confirmed compromise. The title and description text states this and advises no action on a device.
- DNS names stay synthetic reserved names only, never payload, and are escaped as text everywhere.
- Severity, evidence confidence and identity confidence never share a column. Time basis is the source event time; server receive time is kept separately.
- The LLM cannot create facts, change severity, close alerts or resolve incidents; the signal projection contains no names.
- External AI stays disabled by default.

## Rules F2 must follow

Migration 0045. ID-001 and ID-002 v1 join `SIGNAL_SPECS` with `rule_definitions` rows. Classification branches: ID-001 `device`/`low`/evidence `high`; ID-002 `segment_address`/`medium`/evidence `medium`. An `identity_rule_evaluations` table (ID-002 gets a witness snapshot); evidence kind `identity_evaluation` with an FK that binds a matched outcome and the subject. Write only `signal_*` rows with `family='identity'`. Extend the `Rule` enum, the evidence union and the UI renderer, and the retention walk. No private alert tables, endpoints or panels.

## Consequences and accepted limits

- A large cross-cutting change; mitigated by the byte-identical NET/SYS golden test recorded on schema 0043 (now `0046_dns_observations` after the mg098 merge renumber) and by pinned OpenAPI components.
- The DNS-001 backfill has no "created" history row; the anchor is labelled by `registered_at` and the registered-state provenance, as for the earlier backfills.
- Positive DNS observations accumulate until signal-evidence expiry exists (fail-closed on purpose).
