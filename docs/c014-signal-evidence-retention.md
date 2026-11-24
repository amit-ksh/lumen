# c014 - Signal-evidence retention for DNS and passive identity (F1c; ADR-0061; closes R-036)

Scope: expiry markers, typed fences, approval, erasure, recovery and purge for the two signal families (DNS-001; ID-001 and ID-002). It reuses the MG-066 positive-evidence lifecycle (checkpoints 175-200) and does not change the NET or SYS paths. No new product behavior beyond retention: no payload, no remote action, no device advice.

## Built

- **Migration `0046_signal_evidence_retention`** (head confirmed as `0045_passive_identity` first). Expiry approvals gain `review_kind`, `review_family`, `review_incident_id`, `observation_count` and three generated period columns that carry the policy foreign key per kind; `positive_evidence_expiry_cases` accepts `signal`; new `positive_evidence_expiry_observations` typed fences; `signal_alerts` and `signal_incidents` gain expiry markers with composite foreign keys; the four group unique indexes become partial so a new group opens after expiry; erasure manifests may have 1 to 12 phases; `dns_retention_runs` and `identity_retention_runs` receipts; unique policy keys for the two periods. Downgrade refuses once any signal approval, fence, marker or purge receipt exists.
- **Assessment** (`retention/signal_evidence.py`): one signal incident, its alerts, evidence and observations or evaluations; retirement, hold and manual-case checks; verified audit chain; basis is the newest of retirement, incident and alert updates and observation receive times; the digest uses record hashes, never names, MACs or addresses.
- **Approval** (`retention/signal_expiry.py`): audited, idempotent, writes the fences and sets the markers in one transaction. `verified_scope` rebuilds and checks the audit binding.
- **Erasure** (`retention/signal_targets.py`, shared `positive_erasure*`): DNS removes evidence then observations; identity removes evidence, fenced evaluations plus unreferenced sibling decisions, then observations with no remaining decision. Alerts, incident, membership and facts are preserved and sealed.
- **Purge** (`retention/signal_observations.py`): administrator-approved, audited, idempotent, 100 rows per run, never selects an observation any alert references.
- **Recovery**: signal approvals flow through `expiry_evidence`, the recovery record and the offline checker unchanged; resurrected fenced rows, reopened groups and pre-approval restores are blocked. `MIGRATION_HEAD` is `0046`.
- **Reads**: expired signal alerts leave the live alert list, dashboard counts and manual attachment.
- **API**: `GET /retention-signal-incidents/{id}/evidence`, `POST /retention-signal-incidents/{id}/evidence/expiry`, `GET /retention-signal-expiries/{id}`, DNS and identity purge preview, run and receipt. Erasure uses the existing `/retention-positive-expiries/{id}/erasure`. OpenAPI and client regenerated (133 browser operations, was 124).
- **Web**: Settings shows both observation periods with edit actions and a signal-case eligibility lookup (`signal-evidence-retention.tsx`).

## Checks run

See the final section filled from the real runs recorded below.

## Limits and follow-ups

- Purge receipts for the two families are not yet bound into the signed recovery record.
- `tests/integration/test_positive_expiry_storage.py::test_upgrade_and_empty_rollback_preserve_recorded_retention` already fails on the base (it compares the policy table after a downgrade past migrations 0043 and 0045); not changed here.
- An approval UI for signal cases is not built; approval and erasure run through the typed API.
