# ADR-0022: Reviewed fixture completion and final watermark

- Status: Accepted; finite fixture runtime verified in checkpoint 43
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0019, ADR-0021

A finite reviewed fixture completes only after all declared distinct records are
durably stored. A sensor-bearer request on its owned source supplies only a stable
completion UUID. The server derives count, sorted complete-facts digest, original
synthetic interval, final watermark, completing credential and completion time.
No sender count, clock, tenant, sensor, watermark or success assertion is trusted.

One immutable receipt is allowed per tenant/source. Same-key retries return the
original receipt; another key conflicts. Current credentials remain mandatory,
including after rotation. No contact time is refreshed. Already accepted events
suffice after catalog withdrawal: their immutable source pins governed acceptance.
Completion checks count and original time extrema against the manifest, and
rejects clock regression before source/credential creation or latest event receipt.

Receipt, audit append and one pending `source_completed` job commit together.
Composite FKs bind source/sensor/credential, exact declared count/interval and the
completion/source job.
Jobs distinguish `event_ingested` (event ID only) from `source_completed`
(completion ID only). Existing pending jobs become event jobs without being
acknowledged or evaluated.

Fixture event clock basis is explicitly `registered_fixture`, including existing
fixture-only rows. Original skew and source/receive/snapshot times are preserved.
The final watermark equals the registered last synthetic timestamp and is
inclusive: the finite source admits no further distinct events, so its anchors
can later be finalized. This is not live coverage/lateness acceptance.

Ingestion still recovers matching batch receipts and existing event duplicates
after completion, and preserves conflicting-key errors. A new distinct key gets
indexed `source_completed`. Tenant/credential/sensor locks serialize completion,
ingestion, retries and revocation through commit.

Workers may consume completion only when real rule/finalization consequences can
commit atomically. No job is marked done and no evaluation is invented here.
MG-091/043, forwarder recovery, more scenarios, live/PCAP authorization and image
release gates remain required.

## Receipt lifetime amendment

[ADR-0045](ADR-0045-source-retention-state.md) and
[checkpoint117](../117-source-expiry-machine-guards.md) preserve the original
receipts before an explicit source expiry. Once a tenant/source RetentionRun is
persisted, owned registration, source/completion reads, completion retries and
ingestion return fixed HTTP410 source_expired, including for an old batch key.
Authentication and ownership still precede expiry disclosure. Pending, failed
and completed cleanup all fence the identity, independent of clock regression
or later policy changes. Forwarder preserves checkpoint/pending bytes and stops
without automatic re-registration or a new simulation ID. A deliberately new
simulation ID remains distinct. Retention production stays disabled until all
read/worker consumers and bounded audited cleanup are qualified. No existing
developer source is expired by this amendment or its tests.
