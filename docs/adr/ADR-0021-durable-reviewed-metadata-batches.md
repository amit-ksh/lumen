# ADR-0021: Durable reviewed metadata batches

- Status: Accepted; batch/storage runtime verified in checkpoint 42
- Date: 2026-11-05
- Extends: ADR-0009, ADR-0013, ADR-0016, ADR-0019

`POST /api/v1/ingest/zeek/connections` accepts only sensor bearer authority and
registered reviewed fixture sources. Version-one envelopes carry a source UUID,
stable batch UUID and 1–500 indexed rows of `stable_record_key` plus `zeek_json`.
Each JSON string is parsed separately with exact decimals, the closed metadata
allowlist and a 16 KiB byte bound. The envelope is bounded to 1 MiB before parsing.
Strings preserve decimal precision across framework JSON decoding. No packet,
uploaded manifest, caller-supplied tenant or sensor identity is accepted.

New records must match packaged reviewed facts under their declared stable key.
A versioned complete-facts digest canonicalizes decimals and IPs and excludes the
unstable Zeek UID. It detects changes beyond the smaller event fingerprint tuple.
Number encodings are bounded to 100 coefficient digits and exponent magnitude 100;
scaling to milliseconds must not round through the ambient Decimal context.

Ordered semantic row hashes bind each batch receipt. Existing matching batch
receipts return their original indexed outcomes and timestamp, including after
catalog withdrawal. Reusing a batch UUID for other content is an atomic 409.
Equivalent new batches return duplicate event IDs. Conflicting stable keys receive
a safe indexed rejection. Malformed rows persist only a digest and fixed reason;
their input text and untrusted values are never stored or echoed. New records need
available matching reviewed pins; catalog outage returns 503 without durable ACK.

New events, immutable historical mapping/baseline selection at original source
time, bounded identity candidates, normalized batch outcomes, pending evaluation
jobs and audit append commit together before HTTP success. Tenant/credential/sensor
locks serialize retries, revocation and configuration publication. Composite FKs
bind source/segment/fixture, credential/sensor and configuration parent/revision.
Retries do not refresh heartbeat contact or reinterpret attribution.

This increment creates durable pending jobs, not completed detections. Source
completion/watermarks, job leasing/evaluation, forwarder recovery, event read/UI
and all rule acceptance remain subsequent required increments. Historical fixture
clock eligibility will be explicit at completion; wall-clock skew remains recorded.
Live/PCAP and payload-probe authorization/image gates remain unchanged.
