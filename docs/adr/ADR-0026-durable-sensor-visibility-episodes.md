# ADR-0026: Durable sensor visibility episodes

- Status: Accepted; verified implementation in checkpoint 47
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0014, ADR-0024

SYS-001 v1 uses server enrollment/heartbeat receipt time. Age exactly 180 seconds
is not overdue; the first representable overdue instant is basis +180 seconds
+1 microsecond. Never-seen sensors remain unknown during that enrollment grace.
An episode is a visibility gap, never a device failure or compromise verdict.
Use low severity, high confidence in the server-time predicate and unknown device
identity confidence. Sensor identity comes from enrollment/authenticated receipts.
Capture mode and segment remain explicit; contact is not measured capture coverage.

Create a durable timer for each sensor heartbeat sequence, including enrollment
sequence zero. New heartbeats supersede unexecuted prior-basis timers by fencing
their leases, retain completed/failed history and schedule the next deadline.
Every accepted heartbeat atomically queues a versioned receipt evaluation; replay
does not create work or refresh contact. Evaluate immutable predecessor/receipt
facts so downtime that spans a whole gap and recovery cannot erase that interval.
Legacy heartbeat jobs and current timers are backfilled from those stored facts.

One episode per tenant/sensor/predecessor sequence has an owned alert and sensor
incident. A timer can discover an open gap; the receipt evaluator can discover a
closed historical gap or close the same open gap. Exact receipt/sequence/time FKs
bind the basis and recovery. Recovery is the next accepted heartbeat, not a
duplicate old receipt, token rotation, ingestion or source completion. Preserve
first detection and recovery references. Discovery may occur after historical
recovery, so detection time and interval end are separate fields.

Recovery never changes human status, assignment, version or resolution. A later
missed interval creates a new episode/alert/incident. Sensor incidents are their
own domain; do not force them into device/responder grouping. Future authorized
resource/workflow APIs must expose both network and sensor kinds without guessing.

Use existing bounded attempts, opaque expiring leases, tenant-first lock order,
atomic consequences/audit and safe fixed failures. Successful visibility checks
advance a per-sensor server-time high-water mark; a new heartbeat or evaluation
before that mark fails safely. Already-acknowledged duplicates keep their original
receipt. No polling loop invents contact or resolves incidents.

A current timer may overtake a pending historical recovery job. Before opening
the later interval it reconciles the previously open episode against its exact
next immutable receipt in the same transaction. That receipt job keeps its own
lease/state and later confirms the same consequence idempotently. Preserve the
unique open-episode constraint; never guess a recovery time from polling.

The worker rotates fairly among network routing/evaluation, heartbeat evaluations
and due timers. Future timers are scheduled work, not immediate backlog. Bounded
one-shot operation remains; an explicit follow service processes tenant pages,
polls due work and backs off on unavailable infrastructure without losing rows.
No Redis, capture, medical-device agent/control, payload or provider egress is
introduced. Pending unexecuted reconstructible schedules can round-trip migration;
executed timer/job/episode history blocks destructive downgrade.

Require real PostgreSQL tests for grace/threshold microseconds, never-seen/unknown,
duplicate retries, multiple/reordered intervals, worker downtime, lease/heartbeat
races, tenant/receipt/sequence FKs, audit/commit/clock rollback, preserved human
disposition and prior-schema preservation. Continuous service, native synthetic
contact/recovery and all existing resource/browser/security gates need actual
evidence. Full APIs/UI/scenarios/capacity/release and retained features remain open.


[Checkpoint 47](../47-durable-sensor-visibility.md) records 752 passing Python
cases (456 PostgreSQL), actual HTTP/deadline/recovery/outage evidence and all
remaining resource/UI/scenario/capacity/release commitments. This ADR does not
establish full application or production acceptance.
