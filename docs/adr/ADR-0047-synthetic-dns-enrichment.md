# ADR-0047 - Synthetic DNS enrichment and rule DNS-001

- Status - Accepted for MG-080 / FR-022 local implementation, synthetic fixtures only ([checkpoint c007](../c010-dns-enrichment.md)). Zeek's DNS analyzer and SNI stay gated.
- Date - 2026-11-24.
- Related - ADR-0010 (strict Zeek profile), ADR-0016 (immutable baselines), ADR-0021 (retention), ADR-0024 and ADR-0025 (detection scope), ADR-0049 (reviewed synthetic sources).
- Authorization - The user approved DNS enrichment on 2026-11-23 on these conditions: synthetic fixtures only, off by default, a new ADR, an explicit field allowlist, privacy and retention rules, and no payload. Nothing here widens that approval.

## Decision

DNS observations are accepted only as `dns.log`-shaped JSON rows taken from hand-authored synthetic fixtures. No Zeek DNS analyzer output from real traffic, no live capture and no packet payload is accepted or stored.

**Off by default, two switches.** `workspace_settings.dns_enrichment_enabled` (default false, administrator only) and `sensors.dns_enrichment_opt_in` (default false, administrator only, never for `live` sensors). `POST /api/v1/ingest/zeek/dns` refuses with 409 when either is off, before parsing, and writes nothing, not even an audit row. Turning the switch off stops ingest and hides read-time `observed_names`. Rows already stored stay until the retention period removes them.

**Field allowlist (`ZeekDnsQuery`, `extra="forbid"`, `dns_fingerprint_version=1`).**

| Field | Rule |
|---|---|
| `ts` | exact JSON number, microsecond precision, bounded |
| `uid` | `[A-Za-z0-9]{1,128}`, kept only as the original source reference |
| `id.orig_h`, `id.resp_h` | IP literals |
| `id.resp_p` | 0 to 65535 |
| `proto` | `tcp` or `udp` |
| `query` | at most 253 characters, lower-cased, trailing dot stripped, IDNA encoded, LDH labels of at most 63 characters, **must end in `.test`, `.example` or `.invalid`**; `in-addr.arpa` and `ip6.arpa` only for `PTR` |
| `qtype_name` | `A`, `AAAA`, `CNAME`, `PTR`, `SRV` |
| `rcode_name` | `NOERROR`, `FORMERR`, `SERVFAIL`, `NXDOMAIN`, `NOTIMP`, `REFUSED`, or absent |
| `answers` | at most 8 IP literals; names, TXT data and other text are rejected |

The source port, transaction id, TTLs, flags, RTT, class and rejected flag are not accepted. Any other key rejects the row. Rows are 16 KiB at most and batches 500 rows at most.

**Identity and idempotency.** Tenant and sensor come from the sensor credential. Body fields named `sensor_id` or `tenant_id` are rejected at the request or row level. `stable_record_key` is unique per tenant and sensor; the version-1 fingerprint binds tenant, sensor, key, time, endpoints, protocol and normalized name. A repeated key with identical facts is a duplicate; with different facts it is a `record_conflict`. Source time (`observed_at`) and server receive time (`received_at`) are stored separately, and a difference above 120 seconds sets `time_quality = skew_suspected`.

**Conn identity is untouched.** `mediguard_contracts/network.py` is not edited. A regression test pins the conn `CanonicalEvent` fingerprint and record digest to values recorded before this change.

**Reads.** `GET /api/v1/events/dns` and `/{id}`, and `GET /api/v1/dns/alerts` and `/{id}`, require analyst or administrator. Viewers receive 403 because names are raw metadata. `EventDetail.observed_names` (at most 10) is joined at read time by tenant, capture segment, origin IP, answer IP and a window of the 300 seconds before the connection. It is correlation context, never a claim about a process or intent.

**Approved domains (baseline item `approved_domain`).** `baseline_domains` rows hang off an immutable `baseline_revisions` row and are counted by `domain_count`. They are normalized reserved suffixes. Omitting `approved_domains` in a publication carries the previous revision's list forward; an explicit list replaces it; retirement clears it. Configuration-retention erasure removes the rows and zeroes the count.

**DNS-001 v1** (`detection/rules.py:DNS_SPEC`, evaluated in the ingest transaction so the stored decision cannot drift from the baseline snapshot of that moment). Requires a resolved static identity of `high` confidence (the same `unambiguous_high_static` as NET-001/002/004), an active baseline at the observed time, and a non-empty approved-domain list. It matches when the normalized query is neither equal to an approved suffix nor ends in `.` plus one. Matching is on whole labels: `evilcorp.example.test` does not match `corp.example.test`. Outcomes: `matched/domain_not_approved`, `not_matched/within_approved_domains`, or `not_applicable` with `identity_unresolved`, `identity_not_high`, `baseline_not_active` or `domain_baseline_not_configured`. A match creates or extends one `dns_alerts` row per device and 300-second bucket: severity `low`, evidence confidence `high`, identity confidence `high`, with a `dns_alert_matches` link per observation. Severity, evidence confidence and identity confidence stay separate columns. The alert text states that this is an investigative signal, not confirmed compromise. No UI or AI text advises any action on a device.

> Superseded in part by [ADR-0060](ADR-0060-unified-signal-alerts.md): DNS-001 alerts now live in the generic `signal_*` tables and join the unified lists and human workflow; `GET /dns/alerts` was removed. The paragraph below records the original decision.

DNS-001 lives outside the frozen `SPECS` catalog and outside `network_alerts`: observations and alerts carry the rule digest themselves. This keeps the connection-rule queue, positive-evidence retention and incident machinery unchanged.

**Retention.** `retention_policy_revisions.dns_observation_days` (1 to 3650, null and disabled by default) is wired into the policy view, patch, audit field list and read defaults. Identity-retention review lists `dns_evidence` as a device dependency, and the identity commitment includes DNS rows and approved domains.

**Forwarder.** `mediguard-forwarder --dns-fixture <id>` sends only a packaged, digest-pinned fixture (`fixtures/dns-v1`). It has no path, interface or capture argument, no source session and no local checkpoint. Batch ids are derived from the fixture id and an optional run id, so retries are idempotent.

## Consequences and accepted limits

- The reserved-label rule keeps real browsing and customer names out, but it is a guard, not a classifier. Real DNS from a lab must never be pointed at this endpoint.
- Lifecycle still open: executing a DNS-observation purge, receipts and recovery for it, restore coverage, DNS alerts in the unified alert and incident views and in the incident workflow, AI evidence claims for DNS-001, and the DNS-001 NET-style positive-evidence expiry. The policy period is stored and audited but no purge consumes it yet.
- `network_events` stays `fixture`-sourced; DNS has its own table and does not claim a source session.
- Still gated: Zeek DNS analyzer or SNI on real traffic, live capture, any payload.
