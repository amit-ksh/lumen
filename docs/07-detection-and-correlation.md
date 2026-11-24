# 07 — Detection and Correlation Specification

## Principles

[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md) fixes v1 predicates/defaults, late/skew handling, grouping and heartbeat episodes. It resolves the ambiguities below: no active baseline is a configuration gap; NET-003 uses event time only; receive-time fallback is restricted to labelled temporal views. Service remains nullable under [ADR-0010](adr/ADR-0010-strict-metadata-sensor-profile.md).

- Deterministic, version-controlled, reproducible rules.
- Each alert explains its exact predicate and references event IDs.
- A match is an investigative signal, not proof of attack.
- Severity, evidence confidence and identity confidence are separate.
- No LLM evaluation of rules or severity.

## Baseline model

For each demo device: expected peer IP or lab asset, expected destination port/service and transport, optional direction/segment, effective dates, owner/rationale/approval actor and baseline version. Use fixed lab peers; do not rely on public cloud/CDN IP allowlists. Dynamic vendor clouds, DNS/SNI, maintenance schedules and vendor remote sessions are deferred. Admin explicitly approves changes; no automatic learning.

[ADR-0016](adr/ADR-0016-immutable-scoped-baseline-publication.md) and the [baseline checkpoint](37-baseline-publication.md) now implement origin-device policy scoped to a required capture segment. Complete peer/service arrays are approved as immutable snapshots; services optionally scope to an exact peer in that same revision. Choose highest eligible publication version before state/end filtering; no old-policy resurrection after expiry/retirement. An explicit empty active policy and missing configuration remain different states. Missing configuration is a gap, never a blanket alert. Rule predicates and persisted evaluation references still require their own acceptance evidence.

Current network evidence is recorded in [NET-001/002](45-durable-network-evaluation.md)
and [NET-003](46-net003-event-time-windows.md) checkpoints. The latter implements
[ADR-0025](adr/ADR-0025-net003-event-time-and-positive-snapshots.md): source clock
isolation, acceptance-time eligibility, exact inclusive/exclusive edges, late
promotion with immutable positive snapshots and dependency-safe finalization.
All network rules require original high static identity and active policy. Equal
timestamps count within the interval; ASCII stable keys order witnesses. SYS-001,
complete API/UI/scenario/native/live/capacity and release acceptance remain open.

## MVP rules

### NET-001 — Unapproved peer observed

Trigger: an origin device mapped with sufficient identity confidence initiates a connection to a responder IP not in its active peer baseline.

Evidence: event ID, mapping, origin/responder IP, port, transport, baseline version and rule version.

Severity: default `medium`. Confidence may be `high` that peer is absent from baseline for an unambiguous static mapping, but this does not prove malicious intent. Suppression only through an explicit scoped baseline approval; never through AI judgment.

### NET-002 — Unexpected service/port

Trigger: mapped origin device initiates a connection to a responder port/transport combination not approved for that device, even if peer IP is approved.

Evidence: event, mapping and exact mismatch. Default severity `medium`; high only for a specifically documented/reviewed rule.

### NET-003 — Repeated connection failures

Trigger: configured number of failed/unsuccessful Zeek connection states for the same mapped device and responder tuple within a rolling window.

Implementation: define which `conn_state` values count for pinned Zeek version; keep configurable/tested. Use event-time window with bounded late-arrival tolerance. Deduplicate before counting.

Evidence: count, window, tuple, sample event IDs and threshold. Default severity `low` or `medium`; do not infer scanning/DoS without additional evidence.

### SYS-001 — Sensor heartbeat overdue

Trigger: no valid heartbeat within threshold. Set sensor to `stale`; create/update telemetry-gap alert. This means MediGuard may not be receiving telemetry; it does not establish device compromise or failure.

[ADR-0026](adr/ADR-0026-durable-sensor-visibility-episodes.md) implements the
strict >180-second server-time predicate with enrollment grace, durable timers
and immutable next-receipt jobs. Worker downtime cannot erase a whole historical
gap/recovery. One episode per sensor/predecessor sequence owns a low-severity
signal with high predicate confidence and unknown device identity. Recovery
preserves human disposition; later gaps create separate episodes. See
[checkpoint 47](47-durable-sensor-visibility.md) for native and regression evidence.

[ADR-0046](adr/ADR-0046-approved-connection-volume.md) defines the MG-098 per-connection volume predicate, immutable approved limit and original-policy task selection. Storage and publication are in checkpoints 163 and 165. [Checkpoint166](166-connection-volume-runtime.md) adds the isolated schema 0032 rule, original-policy tasks and scoped evidence. Dashboard, assistance, forwarder and recovery acceptance follow the [implementation plan](mg098-connection-volume-plan.md).

## Optional rules (P1)

- DNS query to unapproved synthetic lab domain: implemented as DNS-001 v1 for synthetic reserved-name fixtures only ([ADR-0047](adr/ADR-0047-synthetic-dns-enrichment.md)). It needs `unambiguous_high_static` identity, an active baseline and a non-empty approved-domain list; matches whole labels; severity low, evidence confidence high. Off by default. Its alerts use the unified signal family ([ADR-0060](adr/ADR-0060-unified-signal-alerts.md)): one alert per device and 300-second bucket with typed observation evidence, one automatic signal incident per group, and the same human workflow, export, bundle and assistance paths as other kinds. Zeek DNS analyzer output from real traffic stays gated.
- Passive identity change: ID-001 v1 and ID-002 v1, for synthetic DHCP/ARP fixtures only ([ADR-0048](adr/ADR-0048-synthetic-passive-identity.md), off by default, unified signal family). ID-001 (low, evidence high, identity medium or low): an administrator-approved hardware binding observed at a different address than its previous sighting on the same segment; a static mapping on the observed address, an unbound MAC, no earlier sighting and a renewal at the same address do not match. ID-002 (medium, evidence medium, identity unknown): two or more distinct MACs claim one address on one segment within 60 seconds inclusive; the evaluation stores a witness snapshot. Resolver precedence is static mapping, then bound MAC with a current lease (`dhcp_lease`, medium), then bound MAC with a fresh ARP sighting (`arp_observation`, low); conflicting claims are ambiguous. NET-001 to NET-004 still require `unambiguous_high_static` and their versions are unchanged. Alerts are identity-change signals, not proof of compromise.
- DHCP/ARP identity change with cautious confidence.
- Unusual volume versus fixed synthetic profile; deterministic thresholds only.

## Correlation

Group only when same confidently mapped device and related endpoint/time-window criteria apply. No all-to-all correlation. Describe as temporal co-occurrence, not causation. If clocks skew, use server receive time as fallback and lower time confidence. No process-to-network correlation exists.

The current grouping key is unique among groups still accepting evidence. A
separate positive-evidence expiry can close the exact group under ADR-0045.
A deliberately new reviewed source can then create a fresh group for the same
bucket with independent evidence. [Grouping checkpoint](181-positive-expiry-network-grouping.md)

## Lifecycle and false-positive controls

- Dedupe events before detection.
- Repeated matches may update `last_seen_at`/evidence count, but not erase history.
- Baseline changes affect future evaluations unless audited re-evaluation is explicitly built.
- Human incident status is independent of AI and sensor health.
- Show identity mapping and capture scope.
- No automatic device disconnection/service shutdown.
- Always support “not enough visibility”.

## Rule test matrix

Every rule: trigger, near-miss non-trigger, threshold boundary, duplicate replay, out-of-order timestamp, unknown device, low-confidence mapping, disabled/expired baseline and tenant-isolation test.
