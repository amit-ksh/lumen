# ADR-0048 - Synthetic passive DHCP/ARP identity and rules ID-001, ID-002

- Status - Accepted for MG-081 / MG-098 (identity part) local implementation, synthetic fixtures only ([checkpoint c012](../c012-passive-identity.md)). Zeek DHCP/ARP analyzers on real traffic and any active probing stay gated.
- Date - 2026-11-24.
- Related - ADR-0013 and ADR-0031 (static identity), ADR-0021 (retention), ADR-0047 (the DNS opt-in and ingest pattern), ADR-0060 (unified signal alerts; the identity rules follow its "Rules F2 must follow").
- Authorization - The user approved this on 2026-11-23 on these conditions: synthetic fixtures only, off by default, a new ADR, an explicit field allowlist, privacy and retention rules, no payload, and no active probing. Nothing here widens that approval.

## Context

Static IP mappings (ADR-0013, ADR-0031) are the only identity source for NET-001 to NET-004 and DNS-001. An address alone does not establish hardware identity. Passive DHCP lease and ARP observations can show that a known hardware address moved, or that two hardware addresses claim one address, without touching the device. They are weak evidence, so they must never silently upgrade identity confidence or change any existing rule.

## Decision

**Input.** `PassiveIdentityObservation` (`mediguard_contracts/identity.py`, `extra="forbid"`, `identity_fingerprint_version=1`) from hand-authored synthetic JSONL only.

| Field | Rule |
|---|---|
| `ts` | exact JSON number, microsecond precision, bounded |
| `uid` | `[A-Za-z0-9]{1,128}`, kept only as the source reference |
| `kind` | `dhcp_lease` or `arp_observation` |
| `mac` | normalized to lower-case colon form and **must start with the locally administered synthetic octet `02:`**; a vendor (universally administered) address is rejected |
| `ip` | a unicast host address |
| `lease_seconds` | 60 to 604800, required for `dhcp_lease`, forbidden for `arp_observation` |
| `segment` | optional capture-segment slug; it is a consistency check only and must equal the sensor's own segment, otherwise the row is rejected `segment_mismatch` |

Hostname, client id, vendor class, FQDN, option lists, any payload and any other key reject the row. Rows are 16 KiB at most and batches 500 rows at most. No payload is read, stored or forwarded, and no probe is ever sent.

**Off by default, two switches.** `workspace_settings.passive_identity_enabled` and `sensors.passive_identity_opt_in` (both default false, administrator only, never for `live` sensors). `POST /api/v1/ingest/zeek/identity` refuses with 409 before parsing and writes nothing, not even an audit row, when either is off.

**Identity and idempotency.** Tenant, sensor and capture segment come from the sensor credential; body `tenant_id` or `sensor_id` is rejected. `stable_record_key` is unique per tenant and sensor, the fingerprint binds tenant, sensor, key, time, kind, MAC and address, and a repeated key with different facts is `record_conflict`. Source time and server receive time are separate columns; a gap over 120 seconds sets `time_quality = skew_suspected`.

**Hardware bindings.** `device_hardware_bindings` (one row per tenant, capture segment and MAC) with append-only `device_hardware_binding_revisions` (version, `active` or `retired`, `effective_from`, optional `effective_until`, rationale, actor, recorded time). A revision cannot be backdated (`effective_from >= recorded_at`), so history is never rewritten; the highest version with `effective_from <= t` decides at time `t`. Administrator-only writes with CSRF, version checks and audit (`binding.created`, `binding.published`). Creation requires the device and the segment in the caller's tenant (404 otherwise) and a static mapping of that device on that segment (422 `binding_segment_mismatch`). Bindings are never created from observations; NAC or CMDB suggestions (F11) will also need administrator approval.

**Resolver precedence** (`inventory/resolver.py:resolve_identity`):

1. Static mapping wins (`static_ip`, confidence from the mapping, normally `high`). An ambiguous static result stays ambiguous.
2. A MAC with an approved binding effective at the event time and a current DHCP lease gives `dhcp_lease`, confidence `medium`.
3. A bound MAC with only a fresh ARP observation (300 seconds) gives `arp_observation`, confidence `low`.
4. Two or more MACs with a current claim on the address give `ambiguous` with the claimants counted; no device is guessed. An unbound MAC is not an identity.

A claim ends when the MAC's latest earlier sighting is at another address. `resolve_static_identity` is unchanged and NET-001 to NET-004 keep requiring `unambiguous_high_static`; their rule versions and digests do not change, and a golden test proves NET/SYS reads are byte-identical.

**Rules** (`SIGNAL_SPECS`, family `identity`, `rule_definitions` rows added by migration 0045, evaluated in the ingest transaction in arrival order; nothing is re-decided retroactively when an older observation arrives late).

- **ID-001 v1: a bound MAC at a new address.** For an observation whose MAC is bound at its observed time, compare with that MAC's latest earlier observation on the same segment. `static_mapping_overrides` (not applicable) when the observed address has a static mapping; `no_prior_observation` when there is none; `same_address_as_prior` (not matched) for a lease renewal; otherwise `bound_mac_new_address` (matched). Severity `low`, evidence confidence `high`, identity confidence `medium` (DHCP) or `low` (ARP); an alert's identity confidence is the weakest among its evidence. Subject: the device. An identity change is not proof of compromise.
- **ID-002 v1: an address claimed by at least two MACs within 60 seconds.** Another MAC observed at the same address on the same capture segment within 60 seconds either way (inclusive: 60 matches, 61 does not). Severity `medium`, evidence confidence `medium`, identity confidence `unknown` (no device is asserted). Subject: segment and address. The evaluation stores a witness snapshot of the claiming observations (at most 10), so the alert stays explainable after retention.

Severity, evidence confidence and identity confidence stay separate columns. Alert text states these are investigative signals. No UI or AI text advises any action on a device.

**Storage and unified path (ADR-0060).** `passive_identity_observations`, `device_hardware_bindings`, `device_hardware_binding_revisions` and `identity_rule_evaluations` (one immutable row per observation and rule; unique per observation and rule, so replay adds nothing). Matches go only to `signal_alerts`, `signal_alert_evidence`, `signal_incidents` and `signal_incident_alerts` with `family='identity'`. Evidence kind `identity_evaluation` has a typed reference and composite foreign keys that bind a matched outcome to the same subject (device for ID-001, segment and address for ID-002). The per-rule `classification` check gains `ID-001` (device, low, evidence high, identity medium or low) and `ID-002` (segment_address, medium, evidence medium, identity unknown). Identity rules never add a private alert table, endpoint or panel, and families never merge with NET or DNS incidents.

**Reads and privacy.** Analysts and administrators read `GET /api/v1/identity-observations`, `/identity-observations/{id}`, `/device-bindings`, `/device-bindings/{id}`, `/device-bindings/{id}/revisions` and `/identity/resolution`; viewers get 403. Hardware addresses are sensitive metadata even when synthetic: in the unified alert evidence viewers receive `macs_withheld: true` and no MAC, and the evidence bundle, CSV export and assistance projection never carry a MAC or address (`SignalAlertFact` has none). MACs are rendered as text.

**Retention.** `retention_policy_revisions.passive_identity_days` (1 to 3650, null and disabled by default) is wired into the policy view, patch and audit field list. It is a policy-level period only: no purge consumes it yet. Observations that are alert evidence cannot be deleted (foreign keys are `RESTRICT`). Expiry, fences and recovery for both signal families are F1c.

## Consequences and accepted limits

- A MAC is easy to spoof on a real network. Binding plus a lease is `medium` identity at best and never raises NET-rule identity; the new method is context for humans.
- The reserved `02:` prefix is a guard, not a classifier. Real DHCP or ARP captures must never be pointed at this endpoint.
- ID-001 compares with the previous sighting by arrival-time evaluation. An observation that arrives out of order is evaluated against what is stored and earlier decisions are not revised.
- Observation, binding and evaluation rows are not yet in positive-evidence expiry, fences or the offline checker (F1c).
- Still gated: Zeek DHCP/ARP analyzers on real traffic, live capture, NAC or switch-table sources, active probing and any payload.
