# ADR-0061 - Signal-evidence retention (DNS-001, ID-001, ID-002)

- Status - Accepted for F1c local implementation ([checkpoint c014](../c014-signal-evidence-retention.md)). Completes item 11 of [ADR-0060](ADR-0060-unified-signal-alerts.md) and the identity retention note in [ADR-0048](ADR-0048-synthetic-passive-identity.md). Reuses the positive-evidence lifecycle of [ADR-0045](ADR-0045-source-retention-state.md) and its checkpoints 175-200 without changing the network path.
- Date - 2026-11-24.
- Closes - risk R-036.

## Context

`dns_observation_days` and `passive_identity_days` were stored and audited only. Positive observations (those an alert references as evidence) accumulated because no expiry, fence, erasure or recovery existed for signal cases. The network lifecycle (review, approval, fence, erasure, recovery) is the proven pattern and must not be reinvented.

## Decision

1. **Same lifecycle, new component.** A signal component is one signal incident, every alert grouped into it, the typed evidence behind those alerts and the observations (DNS) or evaluations (identity) the evidence references. It walks observation or evaluation -> evidence -> alert -> signal incident, plus manual cases, holds and the retirement marker. It is eligible only when the incident is retired, no hold or attached manual case exists, the audit chain verifies and the family period (`dns_observation_days` or `passive_identity_days`) has passed since the newest fact in the component (retirement, incident or alert update, observation receive time).
2. **Approval** reuses `positive_evidence_expiries`, its audit action and the exact audit-binding check. The row gains `review_kind` (`network` or `signal`), `review_family`, `review_incident_id` and `observation_count`; `review_source_id` is null for signal rows. The policy foreign key moves to three generated columns (`positive_days`, `dns_days`, `identity_days`) so each approval binds the exact period it used. `positive_evidence_expiry_cases` accepts `kind IN ('network','signal')`. Typed fences live in `positive_evidence_expiry_observations` (`dns_observation` or `identity_evaluation`, plus the owning identity observation). They have no foreign key to the observation tables so erasure can remove the rows; they stay as tombstones.
3. **Markers.** `signal_alerts` gain `evidence_expiry_id` and `expired_incident_id`; `signal_incidents` gain `evidence_expiry_id`. The group unique indexes become partial (`evidence_expiry_id IS NULL`), so after expiry a new group opens in the same bucket. Composite foreign keys tie each marker to an approval, a case row and the incident membership. Expired alerts leave the live alert list, the dashboard counts and manual attachment, as NET does.
4. **Erasure** reuses the audited authorization, hash-chained phase commitments, bounded chunks and sealed journal. Manifests are 1 to 12 phases. DNS removes `signal_alert_evidence` then `dns_observations`. Identity removes evidence, then the fenced evaluations plus sibling decisions of the same observation that no alert references, then observations with no remaining decision. Predicates depend only on the approval scope, never on progress. Alerts, incident, membership and facts are preserved and sealed.
5. **Purge of non-positive rows.** Observations no alert references leave through an administrator-approved, audited, idempotent, bounded run (same pattern as sessions, credentials and heartbeats): `dns_retention_runs` and `identity_retention_runs`, 100 rows per run, cutoff from server receive time. The selection query adds `NOT EXISTS` over `signal_alert_evidence`; the RESTRICT foreign keys back it. Positive rows are never selected.
6. **Recovery.** Signal approvals are part of `expiry_evidence`, the recovery record and the offline checker with no format change. Verification rebuilds the component at the approval clock, compares the preserved-row digest and the sealed journal, and requires every finished phase to be empty. A restore from before approval is blocked (`missing_positive_evidence_expiry`); a resurrected fenced row or reopened group changes the digests and is blocked.
7. **API and UI.** Administrator-only: review and approval by signal incident, a receipt read, erasure through the existing expiry-keyed endpoints, and preview, run and receipt per family for the purge. Settings shows both periods and a signal incident eligibility lookup.

## Boundaries kept

No payload is read or stored. Names and addresses never enter audit rows or digests as text (digests use record hashes). Retirement and retention never advise disconnecting or changing a device. LLM output is not involved.

## Consequences and limits

- Purge receipts for the two families are not yet part of the signed recovery record (no record version bump); only expiry, erasure and fence evidence are. Tracked as a follow-up.
- A replayed batch after erasure creates a new observation id (and a new group); replay protection beyond the original window is not extended.
- Identity detection state (ID-001 prior observation) is derived from stored observations, so purged rows change later "no prior observation" outcomes by design.
- Downgrade of 0046 refuses once any signal approval, fence, closed marker or purge receipt exists.
