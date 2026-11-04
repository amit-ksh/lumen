# Executable contracts and database foundation

## Contract increment: MG-010

Implements the first executable portion of FR-007/020 and NFR-002/003, with replay identity prerequisites for FR-006. The shared `mediguard-contracts` uv workspace package isolates the network contract from API/forwarder implementations. `data/fixtures/metadata-v1/` is a labelled hand-authored synthetic fixture, not a Zeek capture or proof of Zeek version compatibility.

`parse_connection` accepts at most 16,384 bytes, parses source timestamps as decimal JSON numbers, rejects duplicate keys/nonfinite numbers, validates IPs, integer ports/counters, bounded optional fields and a metadata allowlist. Source timestamps preserve at most microsecond precision within the common UTC storage range. Invalid/unrepresentable source time is rejected as a row error, not stored with a fabricated timestamp. Optional service remains null; no port-to-service inference. Duration is bounded to one year and counters to signed 64-bit range. Rejection messages contain safe codes rather than original values.

Tenant/sensor/device body fields and unknown extensions are rejected. Normalization requires an internal source context supplied after future credential/session ownership checks, plus a server event ID and timezone-aware receive time. Unknown identity remains unresolved. Source/receive time, confidence and identity remain separate. The v1 fingerprint is scoped by tenant/sensor/source session/stable key and exact flow identity, independent of regenerated Zeek UID and receive time. Database conflict handling and persisted replay deduplication are still MG-033/035/090 work; a pure fingerprint test does not prove ingestion idempotency.

Tests cover exact timestamps, nullable observations, clock-skew boundaries, regenerated UID replay, source scoping, identity spoofing, payload/unknown fields, bad ports/counters/time/duration/IP, malformed UTF-8, duplicate keys, nonfinite numbers, size bounds and fixture provenance. The initial test expected the wrong UTC hour for its epoch; independent datetime arithmetic confirmed 06:30 UTC, and the expected/receive times were corrected. No production rule was relaxed.

No domain HTTP endpoint or device control is introduced by the contract increment. JSON body streaming limits and auth remain responsibilities of the later ingestion boundary; a line parser alone does not protect an HTTP request.
