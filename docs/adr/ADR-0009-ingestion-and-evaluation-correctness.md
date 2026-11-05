# ADR-0009: Replay identity, durable evaluation and historical evidence

- Status: Accepted for implementation; verification pending
- Date: 2026-11-05
- Extends: ADR-0004, ADR-0005, ADR-0007

## Decision

Use a server-registered `source_session_id` bound to authenticated tenant/sensor, capture segment and mode. Portable fixtures have a reviewed manifest/content SHA-256 and stable record key; a fresh Zeek replay must resolve to the same registered input identity even when Zeek UIDs change. Live sessions have a unique persisted capture epoch. Neither source IDs nor body identity select tenant/sensor. Session registration validates ownership and immutable mode/configuration.

Fingerprint version 1 hashes a canonical tuple of tenant, sensor, source session, stable record key, original source timestamp in integer microseconds, normalized origin/responder IP/port and transport. Original UID is retained for Zeek lineage, not the sole replay identity. Timestamps are decimal-parsed before conversion; fingerprints exclude receive time, mapping, enrichment, rule and baseline revisions. Persist the tuple version and DB uniqueness. Same stable record key with conflicting immutable fields is a conflict, not a silent duplicate. Sensor rotation preserves sensor identity; intentional new simulation runs use a new source session.

Bound bodies before JSON parsing (including chunked requests), bound line/batch size, reject duplicate JSON keys and nonfinite values. Accept only reviewed Zeek fields; trusted IDs and payload-like/unknown extension fields are rejected without echo/logging. Optional absent values remain null. Event source type is determined from registered session mode.

Envelope failure is atomic rejection. For a valid envelope, bounded records may receive individual validation errors. One transaction commits valid new records, their historical mapping/baseline references and detection jobs. Response is returned only after commit: stable batch key, input count and indexed `accepted`, `duplicate`, `rejected` results with safe codes and event IDs for authorized accepted/duplicate records. A transaction outage returns no successful acknowledgements. Do not ACK an outbox job before evaluation and its consequences commit.

Forwarder checkpoints represent the contiguous prefix of durable outcomes. Retry unknown outcomes after response loss. Quarantine permanent row errors durably before advancing past them, with file identity, offset, reason code, length and hash only. Auth failures halt sends and retain position; 413 splits within limits; 429 respects Retry-After; transient failures back off with bounded memory/disk. Checkpoint replacement is atomic and flushed. Rotation, truncation, partial UTF-8 lines, disk full and restart must be tested.

Detection jobs are PostgreSQL rows in the monolith, leased with `FOR UPDATE SKIP LOCKED` and retry metadata. No Redis/Kafka/Celery dependency. Idempotent evaluations use unique rule version/event or sensor-gap episode keys. Alert evidence and incident membership have unique keys. Crash recovery and concurrent workers must produce the same logical results.

[ADR-0024](ADR-0024-durable-rule-tasks-and-network-matches.md) separates generic
outbox dispatch from per-rule completion. `dispatched` confirms only atomic
creation of durable rule tasks. A rule task is acknowledged as `done` only with
its evaluation/consequences; unsupported handlers remain pending. Dispatch never
claims evaluation coverage or relaxes the atomic consequence requirement above.

Mappings and baselines are immutable effective-dated revisions with half-open UTC intervals. Device mapping uses tenant + capture segment + source event time, not IP alone. Zero/multiple matches remain unresolved; preserve candidate ambiguity separately. Baseline selection uses the recorded evaluation time/revision; late events use historical revisions. A baseline published now cannot backdate ordinary approvals. No active baseline means “baseline not configured”, not blanket anomalies. Unknown/ambiguous identity does not produce device-attributed NET alerts. No actual protocol/service is inferred from a port.

## Rule and time policy

Static mapping publication/version order, future schedule cancellation and archive-time semantics are detailed in [ADR-0013](ADR-0013-inventory-and-historical-static-identity.md). Higher eligible publication versions supersede older schedules without rewriting historical rows or previously stored evidence references.

NET-001/002 version 1 require unambiguous high static identity and an active approved baseline. NET-002 evaluates destination port/transport; nullable observed service does not suppress that predicate. Missing service does not establish a service mismatch. Severity remains medium. NET-003 version 1 counts distinct TCP events with states `S0` or `REJ`, same device/responder IP/port/transport, threshold 5, rolling interval `(anchor - 60 seconds, anchor]`. Other states require a reviewed rule version. Equal timestamps break ties by stable record key. Synthetic fixtures must include both states and near misses. No claim of scanning or intent follows.

Eligible live events use a 30-second event-time lateness allowance, tracked per source session; source skew over 120 seconds against receive time is flagged and excluded from event-time threshold aggregation. A skewed outlier must not advance the watermark. Late events remain stored and individually evaluable by NET-001/002 with historical config; threshold evaluation records `late_excluded` rather than silently missing them. Eligible late inserts re-evaluate affected event anchors within the rolling window, using unique evaluation keys. Never blend receive timestamps into NET-003 event-time windows. Temporal co-occurrence views may use receive-time fallback only when explicitly labelled with reduced time confidence.

Historical fixture replay uses its registered synthetic clock and recorded completion/watermark, not today's wall clock; replay order permutations within the lateness policy must converge. Tests inject clock values. Rule reprocessing is an explicit audited version/run; ordinary retries never reinterpret stored evaluation snapshots.

An eligible late insertion recomputes the existing anchor's count under the same evaluation identity; a stored near-miss is not a permanent skip marker. Serialize affected tuple evaluation, preserve emitted positive evidence snapshots, and finalize anchors at the watermark. Grouped alerts retain the union of qualifying match evidence so permitted arrival permutations converge. Test this explicitly before MG-043 is accepted.

[ADR-0025](ADR-0025-net003-event-time-and-positive-snapshots.md) makes that clock
scope and finalization protocol explicit: independent registered source epochs
have independent rolling counters; grouping keys are unchanged. Admission
precedes workers, equal timestamps all count, stable keys order bounded witnesses,
positive snapshots remain, and finalization waits for already-admitted event work.
The [NET-003 checkpoint](../46-net003-event-time-windows.md) records the current
reviewed-fixture evidence and remaining live/scenario/operations acceptance.

Alert grouping is separate from rule predicates. Version 1 groups matching network alerts only by tenant, mapped device, responder tuple, rule version and five-minute UTC grouping bucket. Each match/evaluation remains referenced; first/last source time and evidence count update without deleting history. Network incidents group those related alerts in the same bucket; SYS gaps have their own sensor episode. New evidence does not change human-resolved status; a new episode can form a new linked incident. Baseline edits preserve old alerts.

SYS-001 uses server time: never-seen sensor is `unknown` until enrollment grace expires; `recent → stale` at age strictly greater than 180 seconds creates one unique gap episode. Recovery records an end, preserves alert/history and does not resolve an analyst incident. A later gap is a new episode. Timer execution is durable and safe with multiple workers.

## Consequences and required evidence

Extra source/evaluation/outbox tables and immutable revision references precede detection UI. Composite `(tenant_id, id)` FKs, transaction and row-lock tests use PostgreSQL, not SQLite. Required tests cover source-ID spoofing, fresh Zeek runs, duplicate/reordered batches, conflicting keys, crash points, concurrent workers, time boundaries, baseline transition, unresolved identity and preserved human status. Thresholds are engineering defaults, not clinical or attack-confidence claims.
