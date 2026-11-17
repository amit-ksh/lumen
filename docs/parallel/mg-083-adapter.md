# MG-083 local network metadata adapter

Decision MG-083-D1, 17 November 2026. Local implementation decision under
ADR-0004/0009/0010/0021/0027. No boundary expansion, delivery or release approval.
Requirements: retained MG-083; FR-007/019/020; NFR-003/004/006/010.

## Interface and authority

`mediguard_api.adapters.network.to_ocsf(event, source=context)` and `to_ecs`
take the existing `CanonicalEvent` and internal `SourceContext`. They return one
deterministic UTF-8 JSON byte string, capped at 16384 bytes. There is no clock,
database, network, filesystem, batch, retry, destination or public API operation.
`AdapterError` exposes only `invalid_metadata`, `source_mismatch` or
`metadata_too_large`. Oversized output is rejected atomically, never truncated.

The caller must perform existing authorization and tenant-scoped selection before
calling. `SourceContext` must come from authenticated server-side sensor/source
ownership checks, never an event/request body. The adapter revalidates exact
model types and requires equal tenant, sensor, source session, capture segment
and fixture IDs. It cannot establish authorization by itself. Only fixture-mode
metadata with null observed application service is supported under the current
reviewed source boundary. Unregistered live/PCAP collection is not enabled.

Only explicitly named canonical facts are retained. Unknown fields, untyped
dictionaries, bytes, ORM instances, forged model extensions, invalid counters,
naive timestamps, unbounded decimals and non-null service are rejected without
echoing values. IPv4 and IPv6 are supported; scoped IPv6 addresses are rejected
because an interface zone is not a portable target IP address. Zero ports and
zero counters are real values. There are no free-form text fields in this
canonical contract. Unicode, control characters and markup in its constrained
identifiers are rejected; JSON encoding also escapes strings and control codes.
Future consumers must still use text rendering, not embed JSON as HTML.

## Official version pins and validation limits

OCSF is pinned to **1.6.0**, Network Activity class 4001, with no optional
profiles/extensions. Sources:

- [Official versioned class documentation](https://schema.ocsf.io/1.6.0/classes/network_activity).
- [Official complete class JSON Schema](https://schema.ocsf.io/schema/1.6.0/classes/network_activity?profiles=).
- [Tagged class definition](https://github.com/ocsf/ocsf-schema/blob/1.6.0/events/network/network_activity.json).
- [Tagged metadata](https://github.com/ocsf/ocsf-schema/blob/1.6.0/objects/metadata.json)
  and [traffic](https://github.com/ocsf/ocsf-schema/blob/1.6.0/objects/network_traffic.json).

The exact downloaded JSON Schema bytes have SHA256
`0a7f5cabc5fb25f783fe313f43d25ab1cf6d811e01faae5b3d3c2e51b2d81174`.
Offline tests check that hash, validate the schema itself, then validate complete
emitted documents using `jsonschema` Draft7Validator. The server export is an
official generated schema, not a locally invented subset. Its `$id` is generic;
the versioned download URL, downloaded bytes and source identity are retained.
The extra class/type arithmetic and timestamp/counter semantic tests remain
necessary because the generated JSON Schema does not encode every OCSF rule.

ECS is pinned to **9.2.0**:

- [Official tagged generated field definitions](https://github.com/elastic/ecs/blob/v9.2.0/generated/ecs/ecs_flat.yml).
- [Official generated artifact documentation](https://github.com/elastic/ecs/blob/v9.2.0/generated/README.md).
- [Official guidance on custom namespaces](https://www.elastic.co/docs/reference/ecs/ecs-custom-fields-in-ecs).

The exact YAML bytes have SHA256
`347a98454b99ce0906176005d8a0a3c59c0b2bb7ee3966c2e4c8040247e608fa`.
ECS supplies field types and allowed categorization values, not an equivalent
event JSON Schema. Offline tests check every emitted standard leaf against the
complete pinned definitions, enforce integer/IP/date/keyword types, int64 limits
and defined allowed values, and assert the intended event categorization. This
is a tested mapping of the supported fields, not certification, full ECS coverage
or proof of acceptance by a particular Elasticsearch deployment.

Both unmodified upstream artifacts are compressed losslessly with deterministic
gzip and bundled under `apps/api/tests/adapters/schemas`, with original licenses
and a source/hash manifest. Tests decompress and verify the original bytes.
No upstream generated schema is hand-edited. Runtime conversion has no schema
validator dependency and performs no downloads.

## Exact source-to-target mapping

All source facts below are the canonical values after existing approved
normalization, not the original Zeek JSON spelling or packet data.

| Canonical source | OCSF 1.6.0 | ECS 9.2.0 |
|---|---|---|
| Event kind | `class_uid=4001`, `category_uid=4`, `activity_id=6` (Traffic), `type_uid=400106` | `event.kind=event`, `event.category=[network]`, `event.type=[connection]` |
| Source observation time | `time` integer UTC epoch milliseconds, floored; exact UTC microseconds also in `metadata.original_time` | `@timestamp` UTC string with six fractional digits |
| Server receive time | Exact `received_at` in the retained metadata namespace only | `event.created`: first MediGuard pipeline receipt; exact retained `received_at` also present |
| Event UUID | `metadata.uid` | `event.id` |
| Trusted tenant | `metadata.tenant_uid` and retained `tenant_id` | Retained `tenant_id` only |
| Origin/responder IP | `src_endpoint.ip` / `dst_endpoint.ip` | `source.ip` / `destination.ip` |
| Origin/responder port for TCP/UDP only | `src_endpoint.port` / `dst_endpoint.port` | `source.port` / `destination.port` |
| Canonical TCP/UDP transport | `connection_info.protocol_name` | `network.transport` |
| ICMP or unknown transport | Omit standard protocol name and endpoint ports; retain original transport and numeric values | Omit `network` and endpoint ports; retain original transport and numeric values |
| Direction relative to monitored environment | `connection_info.direction_id=0` (unknown) | Omit `network.direction` |
| Origin/response byte counts | `traffic.bytes_out/bytes_in` | `source.bytes` / `destination.bytes` |
| Origin/response packet counts | `traffic.packets_out/packets_in` | `source.packets` / `destination.packets` |
| Missed bytes | `traffic.bytes_missed` | Retained `missed_bytes` only |
| Duration in exact decimal milliseconds | `duration` only when integral milliseconds | `event.duration` only when scaling to nanoseconds is exact and integral |
| Sensor role | Retained source identity | `observer.type=sensor`; actual source ID stays in retained metadata |
| Schema identity | `metadata.version=1.6.0`, `metadata.product.name=MediGuard` | `ecs.version=9.2.0` |
| Alert severity absent from canonical event | `severity_id=0` (Unknown); retained `severity=null` | Omit `event.severity`; retained `severity=null` |
| Evidence confidence absent from canonical event | Retained `evidence_confidence=null`; no finding confidence | Retained `evidence_confidence=null`; no invented score |
| Original identity confidence | Retained `identity_confidence` | Retained `identity_confidence` |

The closed retained namespace is `unmapped.mediguard` in OCSF and `MediGuard`
in ECS. It contains every currently supported canonical field by explicit
allowlist: schema/fingerprint versions; event, tenant, source, source-session and
capture-segment IDs; source type/event ID/stable key/fingerprint; observed and
received time/time quality; both IPs/ports and transport; service/connection
state/duration; origin/response bytes and packets/missed bytes; fixture/device/
mapping/baseline references; identity method/confidence. It adds only
`adapter_version=1`, `data_scope=synthetic_lab`, `severity=null` and
`evidence_confidence=null`. A field-set regression test makes canonical contract
growth require an explicit adapter decision instead of silently forwarding it.

## Precision, nulls and omissions

Exact retained timestamps are UTC strings with six fractional digits. Source and
receive clocks never substitute for one another. OCSF's required standard `time`
loses submillisecond detail; `metadata.original_time` and the retained fact keep
it. ECS date ingestion can depend on destination storage configuration, so the
retained original remains authoritative for microsecond precision. No floating
point epoch conversion is used, including the maximum year9999 timestamp.

Standard counter fields are JSON integers through signed-int64 maximum. Every
retained counter is additionally a decimal string, preventing browser/JSON
number rounding above 2**53. No sums/totals are generated, so incomplete counters
cannot become invented totals and two maximum counters cannot overflow a sum.
Null optional standard fields are omitted; their retained facts remain null.
No missing count becomes zero. Duration uses bounded, exact decimal text in the
retained namespace. Subunit durations are omitted from standard integer fields
instead of rounded; exact scaling uses the existing decimal helper independently
of the caller's Decimal context. Canonical numeric value/precision is preserved;
original raw-input lexical formatting is not available and is not claimed.

Zeek's numbers called ports in ICMP flows are pseudo-ports, not TCP/UDP endpoint
ports. Its broad `icmp` transport label also does not distinguish ICMP from
ICMPv6. The canonical DTO does not retain a numeric IP protocol or the separate
ICMPv6 flag. Therefore the adapter emits standard port and IANA protocol-name
fields only for TCP/UDP. ICMP and unknown observations keep their original
`origin_port`, `responder_port` and `transport` in retained metadata. No ICMP
type/code, exact IANA number/name or IP-family-derived replacement is inferred.
Zero is still a valid TCP/UDP port and all original numeric values survive.

This corrects the original local candidate, whose general field-type/schema
checks accepted misleading ICMP port/protocol semantics. The regression runs
hand-authored synthetic ICMP metadata through the actual parser, normalizer and
both adapters. Primary references:

- [Zeek9.0.1 connection log semantics](https://github.com/zeek/zeek/blob/v9.0.1/scripts/base/protocols/conn/main.zeek).
- [Zeek9.0.1 transport enum and separate ICMPv6 flag](https://github.com/zeek/zeek/blob/v9.0.1/scripts/base/init-bare.zeek).
- [Tagged ECS network definitions](https://github.com/elastic/ecs/blob/v9.2.0/schemas/network.yml).
- [IANA protocol registry](https://www.iana.org/assignments/protocol-numbers/protocol-numbers.xhtml).

There is no derived end/processed/ingested timestamp, endpoint-assignment
certainty, application service, IANA protocol number, IP-family label, connection
success/failure, disposition, control action or alert/finding claim. Original
connection state is retained as evidence without reinterpretation. Device
references do not become hardware, operating-system, process, user or filesystem
telemetry. No process/PID/executable, credentials, sessions, original row, payload,
clinical impact or compromise fields can enter the output.

`CanonicalEvent` does not contain the event-read projection's additional history,
IP-byte counters, local flags, IP protocol number, snapshot/candidate details or
alert evidence. These are not silently inferred or read from an ORM. Adapting
additional canonical classes or fields requires an explicit reviewed mapping and
new tests. This adapter does not adapt alerts/incidents or enable MG-084 delivery.

## Running the scoped gate

Use `uv sync --locked --all-packages`, then
`uv run --locked --all-packages pytest apps/api/tests/adapters -W error`.
No database is required. The user approved adding `jsonschema==4.26.0` to the
workspace dev group in this isolated branch. The generated workspace lock now
includes its five test packages, preserving all81 existing package identities.
The existing CI setup installs the dev group, so no separate CI install step or
workflow change is needed. Production exports exclude all five added packages.
The adapter's existing generated hashed `requirements.txt` remains available for
standalone test environments with the same versions; it is not a runtime input.

A persistent E2E test starts Python with `-I` in a temporary directory and a
minimal environment containing only the Windows OS path when needed. It loads
the reviewed packaged fixture, normalizes it with internal source context,
emits both target documents and checks untyped/oversized/body-authority rejection.
The parent validates both outputs against pinned target definitions and compares
the original clocks and authority. It does not inherit provider configuration.
The complete adapter suite also passes from the extracted API source archive
using installed wheels and packaged fixture data, without repository conftest or
checkout-only fixture paths. This is local library/package E2E acceptance, not
remote CI, a new HTTP consumer or authorized delivery.

Actual commands, failures, acceptance receipts, package identity checks and
integration requirements are in [the continuation state](mg-083-state.md).
MG-084 authorization/egress, live sensor/privacy gates, database/Zeek security
findings, broader capacity/restore and independent release acceptance stay open.
