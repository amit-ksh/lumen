# ADR-0025: NET-003 admission, rolling anchors and positive snapshots

- Status: Accepted; reviewed-fixture implementation verified in checkpoint 46
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0016, ADR-0022, ADR-0024

Implement the retained NET-003 v1 predicate: five distinct eligible TCP `S0`/`REJ`
events in `(anchor - 60 seconds, anchor]`, at the same confidently mapped device
and responder tuple. Use each event's original high static identity and active
approved policy; insufficient identity/policy remains an explicit gap. Neither
peer approval nor service labels establish connection success. Severity is medium;
predicate confidence and identity confidence remain separate from time quality.

A registered source session is the event-time clock domain. Rolling aggregation
uses that domain as well as device/tuple: unrelated capture epochs and intentional
simulation runs do not contribute failures to one another. This makes the clock
scope of ADR-0009's per-source lateness policy explicit. Alert/incident grouping
retains its existing source-independent key; separate runs can add real match
evidence to the same group. Cross-source temporal correlation is not silently
treated as one connection-failure counter.

Persist admission time eligibility with the event transaction, before workers.
Track each source's greatest eligible source timestamp and a 30-second lateness
watermark. An observation strictly before the prior watermark is `late_excluded`;
the equality boundary is eligible. Skew strictly over 120 seconds is excluded for
an eventual live clock and never advances the watermark. Reviewed fixtures use
their registered synthetic clock, retaining wall-clock skew as metadata. Current
registration remains fixture-only; this does not enable live capture.

All timestamps in the interval are counted, including equal timestamps. Stable
ASCII record keys order deterministic witness samples and anchor processing;
they do not change the timestamp interval. Retries never re-admit events or move
the watermark. Admissions of existing single-record legacy sources are labelled
backfills. Upgrade rejects ambiguous legacy histories spanning over 30 seconds
instead of inventing an unrecorded arrival order.

An eligible insert evaluates its anchor and recomputes affected unfinalized
anchors under tenant serialization. A near miss can become positive under the
same evaluation identity. Counts are monotonic; emitted positives are never
withdrawn by an ordinary retry. Every changed positive count preserves a new
immutable snapshot with exact count and five deterministic distinct event
witnesses. The anchor exposes the latest count; earlier positive snapshots remain.
Alert match evidence is the union of positive anchor evaluation identities, so
permitted arrival permutations converge without deleting historical snapshots.

Finalize anchors strictly before the running watermark only after the source's
event outbox and NET-003 tasks have caught up. This prevents a worker from sealing
an anchor before an already-admitted late event's task runs. The fixture completion
task is claimable only after those dependencies are done; it binds the existing
all-record receipt, finalizes inclusively through its final watermark and records
completion atomically. Failed children leave visible pending dependency work.

Reuse fenced leases, transactional audit/consequences and original policy facts.
Bound sources/affected-anchor reads by the reviewed 10,000-record limit and store
five witnesses per positive snapshot. No payload, patient/clinical simulation,
new provider egress, control action or public resource endpoint is introduced.
Tests must cover exact edges/ties, both failure states, near misses, unresolved/
inactive history, duplicate/reordered replay, source/tenant separation, late-anchor
promotion, immutable positive snapshots, finalization/worker order, crashes and
prior-schema data preservation. Full SYS-001, API/UI, native/live and release
acceptance remain required.
