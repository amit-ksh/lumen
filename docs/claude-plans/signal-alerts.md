# F1b: unified "signal" alert family (Opus design, 24 Nov 2026)

This puts every non-NET, non-SYS rule (DNS-001 now, ID-001/ID-002 in F2, later rules) on one path into the human workflow. It is ADR-0060, which supersedes ADR-0047's "outside SPECS / outside network_alerts" paragraph and extends ADR-0028/0029.

## Approach
SYS-001 keeps its own tables but joins the workflow through `investigation_handles(tenant_id, kind, id)` (ADR-0029). F1b adds exactly one more kind, `signal`, backed by generic tables. NET/SYS tables and the `SPECS` digests stay untouched, so byte-identical NET/SYS behavior is provable.

## Schema (migration 0044_signal_alerts)

**`signal_alerts`**
- Columns: (tenant_id,id) unique; family (`dns`, later `identity`); rule_id, rule_version, spec_sha256 (FK to rule_definitions); subject_kind; bucket_at; severity; evidence_confidence; identity_confidence; title, description; match_count; first/last seen; created/updated; evidence_expiry_id; expired_incident_id.
- Subject: `device` needs device_id. `segment_address` needs capture_segment_id plus subject_ip and no device (for ID-002).
- Severity is low or medium only (high needs an ADR). Evidence confidence is high or medium. Identity confidence is high, medium, low or unknown.
- A per-rule `classification` CHECK pins each rule's shape, for example DNS-001 = dns/device/low/evidence high/identity high. Follow the NET-004 precedent in 0032.
- Active-group partial unique indexes per subject kind, over (tenant, rule_id, rule_version, subject…, bucket_at) WHERE evidence_expiry_id IS NULL.

**`signal_alert_evidence`**
- evidence_kind and the typed ref columns: `dns_observation_id` now, `identity_evaluation_id` in F2.
- CHECK `typed_ref`: exactly one ref is set.
- Composite FK to a new unique key on dns_observations (tenant_id, id, device_id, rule_id, rule_version, eval_outcome), so evidence points only at positive, matched decisions for the same subject.
- Unique (tenant, evidence_kind, ref, rule_id) makes replay idempotent. All FKs are RESTRICT.

**`signal_incidents` and `signal_incident_alerts`**
- Shaped like network_incidents (status, version, assignee, resolution), plus family, subject, bucket_at, `severity_max` in low/medium, alert_count and evidence_expiry_id.
- Grouping key: (tenant, family, subject, bucket_at). Families never merge with each other or with NET.

**Workflow**
- `investigation_handles` gains signal_id with an FK and a `kind='signal'` branch.
- `manual_incident_alerts` gains signal_id with an FK and a typed_alert branch.
- Audit gains resource types `signal_incident` and `signal_alert`.

## Catalog
- `SPECS` stays frozen.
- Add `SIGNAL_SPECS=(DNS_SPEC,)`, `CATALOG=(*SPECS,*SIGNAL_SPECS)` and a `RULE_FAMILY` map outside the spec JSON.
- 0044 inserts the DNS-001 rule_definitions row and widens the known-version CHECK.
- The worker dispatches by SUPPORTED, so there is no rule_tasks row for DNS-001.
- A frozen-catalog test compares against CATALOG, and a new test pins the SPECS digests as literals.

## DNS-001 data migration (inside 0044)
1. Copy dns_alerts into signal_alerts with the same UUIDs; the audit chain is not rewritten.
2. Copy dns_alert_matches into signal_alert_evidence.
3. Backfill signal_incidents and handles, with initial_state labelled `schema_0044_backfill` and no invented history. (Implemented as the existing `registered_state` anchor plus the registration time, because `initial_state` is a plain `Disposition` that rejects extra keys: see c011. Migrated handles therefore carry no `schema_0044_backfill` string; T2 item B12.)
4. Drop dns_alerts and dns_alert_matches; keep dns_observations.
5. Downgrade copies back only if every row is DNS-001 with no activity, links, holds, retirements or expiry markers. Otherwise it refuses.
6. Bump MIGRATION_HEAD and the legacy helpers.

`dns/service.consequence` then writes signal_* rows and registers incidents through `registry.register`.

## Retention and recovery
- `dns_observation_days` never purges positive observations: the FK is RESTRICT and the purge query adds NOT EXISTS against signal_alert_evidence. It fails closed until signal expiry exists.
- Add expiry markers on the signal tables. Widen `PositiveEvidenceExpiryCase.network_only` to kind IN (network, signal). Add `positive_evidence_expiry_observations` as typed fences.
- `positive_evidence.assess` walks observation → evidence → alert → signal incident and any manual cases, plus holds and retirements. Eligible only when every case is retired and unheld and the period has passed.
- `investigation_recovery`, `positive_expiry_recovery` and the offline checker verify the observation fences. A restore must never bring back a fenced observation or reopen a closed group.
- The identity-retention review counts signal evidence.

## API, client and UI
- Kind becomes network|sensor|signal, and IncidentKind adds signal. The Rule enum adds DNS-001. The cursor kind and ExportRecord.kind add signal.
- Saved filters stay at schema_version 1.
- New `SignalAlertView` and `SignalIncidentView`, keeping the three confidence fields separate and `time_basis=source_event_time`.
- Evidence item `DnsEvidence`. Viewers get names withheld (`names_withheld: true`) in lists, CSV, bundle and AI projection. The bundle and AI get `SignalAlertFact` with no names.
- List merging goes to 3 branches (alerts) and 4 (incidents); the keyset (created_at, kind, id) is unchanged.
- Web: kind and rule filters, a per-evidence_kind panel (DNS facts in `<bdi>` as text), and record/activity/hold/retirement/CSV/manual-attach accept signal.
- REMOVE `GET /dns/alerts` and `/dns/alerts/{id}`, and the DNS-001 section of dns-panel. Keep observation browsing, observed_names, settings and opt-in.

## Tests
- NET/SYS golden JSON recorded on 0043 and compared on 0044 (alerts, incidents, evidence, snapshots, CSV bytes, bundle, AI projection), with NET/SYS OpenAPI component schemas unchanged and SPECS digests pinned.
- Cross-tenant 404 for every signal resource. Viewer redaction. Viewer 403. CSRF/Origin.
- End to end: fixture → DNS-001 → unified list → assign/status/note/hold/manual attach/CSV/bundle/assistance/saved filter. Replay makes no duplicates.
- Migration: a populated upgrade keeps IDs, counts and the audit chain. Downgrade succeeds when clean and refuses when dirty.
- Retention: a positive observation can't be deleted, a held or unretired case is ineligible, approval/fence/erasure/recovery run, a pre-approval restore is blocked, and a new group opens after expiry.
- F1 browser and e2e tests that hit the removed endpoints are UPDATED, not skipped.

## Order
1. ADR and catalog.
2. 0044 and models.
3. DNS writer.
4. Reads, views and evidence.
5. Workflow registry, manual links, audit.
6. Exports, bundle, AI, saved filters, dashboard.
7. Retention and recovery.
8. OpenAPI, client and UI.
9. Remove the DNS alert endpoints and panel.
10. Docs and checkpoint.

## Rules F2 must follow
- Migration 0045.
- ID-001 and ID-002 v1 go in SIGNAL_SPECS with rule_definitions rows.
- classification branches: ID-001 device/low/evidence high; ID-002 segment_address/medium/evidence medium.
- An `identity_rule_evaluations` table; ID-002 gets a witness snapshot.
- Evidence kind `identity_evaluation` with an FK binding a matched outcome and the subject.
- Write only signal_* with family=identity. Add to the Rule enum and the evidence union, plus a UI renderer.
- Add identity components to the retention walk and fences.
- NO private alert tables, endpoints or panels.

## Risks
- A large cross-cutting diff.
- Index and deadline checks on 3- and 4-branch merges.
- Viewer redaction in every surface.
- Backfill without a "created" audit row (labelled).
- Codex migration-number collision.
- Positive DNS rows accumulate until signal expiry exists (fail closed, intended).
