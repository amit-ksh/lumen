# ADR-0049 - Reviewed synthetic-PCAP source through header-only Zeek

- Status - Accepted for MG-030/031/090 local implementation ([checkpoint c006](../c006-reviewed-pcap-source.md)). Resolves OD-003 for synthetic input only.
- Date - 2026-11-24.
- Related - ADR-0010 (strict profile), ADR-0019 (reviewed source sessions), ADR-0020 (pinned offline Zeek), ADR-0023 (reviewed forwarder).

## Decision

A sensor declared `pcap_replay` may register a source session with `{input_kind: "reviewed_pcap", catalog_id}`. The server resolves the catalog entry from a packaged catalog (`mediguard_contracts/fixtures/pcap-v1/catalog.json`) and derives every digest itself. The request carries no digest, tenant, sensor or source type, and unknown fields are rejected (422).

Each catalog entry records the generator file digest, the PCAP digest, the pinned Zeek runtime digest, a declared `payload_bytes` of 0, the expected event count, stable record keys and the packaged Zeek `conn.log` with its digest. The generator-side assertion `assert_zero_payload` verifies that every packet is exactly Ethernet, IP and transport headers. The catalog loader refuses a log whose digest differs, one that claims a service or non-zero application bytes, and any entry without a native Zeek output (such an entry is listed in the catalog but never registrable).

`source_sessions` gains `pcap_sha256` and `zeek_runtime_digest`. CHECKs allow `source_type` in (`fixture`, `zeek`) and `provenance` in (`hand_authored_synthetic`, `reviewed_synthetic_pcap`), and bind them: a zeek session must be `reviewed_synthetic_pcap` with both digests present and hex; a fixture session must have neither. `source_completions.clock_basis` may be `zeek_ts` and the service writes it for zeek sources. Migration `0042_pcap_sources` preserves data; its downgrade refuses while any zeek source or `zeek_ts` completion exists.

`scripts/mg.py pcap-source <catalog_id>` takes only a catalog id. It rebuilds the PCAP from the fixed generator, checks its digest and zero payload, runs the existing pinned strict container (no network, read-only, all capabilities dropped), refuses any output other than `conn.log` (plus the two owned diagnostics files), compares the connection facts (not the fresh UIDs) with the reviewed log, and only then hands off to the forwarder with `--pcap-catalog`. The forwarder sends the packaged reviewed log, so the catalog digest, not the fresh run bytes, is what the API verifies.

The sensor view exposes `source_provenance` (latest source session of that sensor) and the sensor UI shows it as a badge.

## Consequences and accepted limits

- Provenance lives on the source session. `network_events.source_type` and `clock_basis` stay `fixture` / `registered_fixture` for now (event schemas, adapters and views are pinned to that literal). A follow-up should widen them.
- The retention replay catalogue (`approved_fixtures()` use in configuration and identity review binding) does not yet include PCAP entries.
- The NET-003 end-to-end tests use a temporary catalog whose `conn.log` is hand-authored fixture content, not Zeek output, because the pinned image is not present on the build machine. Only `header` and `matrix` carry native Zeek 9.0.1 output; the `failures` and `failure-near-miss` captures are catalogued without output until `mg pcap-source` can run natively.
- Still gated: live interface capture, external PCAPs, payload-sentinel probe, MG-107 image findings.
