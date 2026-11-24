# 11 — Privacy and Data Classification

[Checkpoint169](169-cited-local-volume-assistance.md) keeps connection-volume counters and numeric limits outside minimized assistance facts. The local bundle adds only the verified rule/reason and existing scoped aliases; original arithmetic stays behind the established evidence role checks. Selected NET-004 taxonomy is explicitly blocked at the provider boundary pending MG-075 review.

[Checkpoint108](108-assistance-api.md) and [checkpoint109](109-assistance-review-ui.md)
locally verify analyst/admin Origin/CSRF, tenant/actor and fresh-evidence checks
around provider-free preparation. Citation maps stay local. The UI retains the
draft during source inspection and requires explicit human review/edit/save
through the ordinary note workflow. No raw packet data or human narrative is
forwarded; no stored key is read. Finite native/browser proof does not approve
provider disclosure or full release. Synthetic-only/minimization reviews remain.

## Local structured assistance boundary

[Checkpoint106](106-evidence-grounded-assistance.md) accepts only exact minimized
BundleFacts. Full local UUID navigation, raw addresses, notes, human names,
credentials, ORM records and OCSF/ECS standard output are not eligible input.
The explicit transport sends no ambient key, cookies, files, tools or history.
It rejects credentials duplicated into its URL/body and bounds all bytes/time.
Synthetic HTTP tests do not approve actual disclosure. All minimized metadata
still requires MG-075 intended-use/provider/tier/location/retention and explicit
repository-key review before egress. Settings remains disabled; no actual key,
patient traffic or live provider request is used. MG-074 reauthorizes
and compares fresh facts after waiting; drafts require human review.

## Privacy posture

MVP uses synthetic lab traffic only. MediGuard collects connection metadata rather than packet payloads, but metadata is not automatically non-sensitive: IPs, device names, DNS queries, hostnames, timestamps and communication patterns can reveal people, facility or operational details.

Do not claim PHI is impossible in arbitrary captures. “No PHI” applies only to reviewed synthetic fixtures and no real patient traffic.

## Data classes

| Class | Examples | MVP handling |
|---|---|---|
| Public | Public docs, release notes | May be public |
| Internal | App config, synthetic rules/fixtures | Repo access controlled |
| Sensitive operational metadata | IP/port, hostnames, device mapping, sensor interface, notes | Minimize, restrict, redact logs, bounded retention |
| Secrets | Sensor tokens, session secret, passwords, API keys | Never log; hash/tokenize; secret manager in deployment |
| Restricted health/personal | PHI, patient identifiers, clinical records, linked personal metadata | Prohibited in demo; future use requires formal privacy/legal review and controls |

## Formatted investigation-note source

[Checkpoint99](99-safe-note-format-api.md) adds a bounded representation marker
to the existing sensitive operational annotations. Plain/Markdown source remains
untrusted text, with the same tenant roles, original authorship and retention
obligations. Source may contain HTML-like text; storing a format does not make
that text safe to execute. Raw HTML, active URLs and media fetching remain
prohibited in the planned renderer. No provider request, patient/clinical input,
packet content, new logging or browser content storage is introduced. Existing
notes remain explicitly plain, with original data and operation proofs preserved.
Actual formatted UI safety remains a separate acceptance dependency.

## Private saved predicates

[Checkpoint97](97-private-saved-filter-api.md) stores bounded named query
predicates, which remain sensitive operational metadata. Access is private to
the authenticated tenant/user and current resource role. No cached result,
packet content, sharing or provider egress is introduced. Audit retains only
changed field names and resource references, without names or predicate values.
Explicit versioned deletion removes the preference row; it does not prove
backup erasure or replace the retained MG-099 retention commitment.

[Checkpoint98](98-private-saved-filter-ui.md) adds the private browser consumer.
Draft fields, page cursors and result records are excluded from saved predicates.
No preference content is added to local storage, logs or provider egress. Fresh
owned receipts/readback precede success; failed reads hide unavailable content,
and navigation/session changes cancel stale editor work. A real deletion receipt
and fresh absence check remain application evidence, not backup-erasure proof.
Synthetic-only use and the existing retention/privacy gates stay unchanged.

## Collection minimization

- `conn.log` only for MVP.
- No packet payload capture; synthetic fixtures only.
- DNS logs disabled by default. The only approved path is synthetic reserved-name fixtures under [ADR-0047](adr/ADR-0047-synthetic-dns-enrichment.md); see the DNS section below.
- Do not collect clinical values or treatment data.
- Keep notes concise and prohibit PHI in demo guidance.
- Pseudonymize identifiers before optional external AI; synthetic only for MVP.

## Access and retention

Apply roles to inventory/events/incidents/audit. Restrict raw event view. Retention must be configurable and entity-specific; do not assume a universal legal period. Deletion/export is authorized and audited. Local fixtures and production logs have separate policies.

[NET-003 derived evidence](46-net003-event-time-windows.md) adds source watermarks,
eligibility reasons, exact counts, anchor/event/configuration references and five
event witnesses per immutable positive snapshot. Treat these as sensitive
operational metadata with the same tenant/access/logging boundaries as source
events. They contain no packet payload or clinical fields. History is protected
by restricted FKs/application writes; configurable retention/deletion remains
MG-066, and privileged SQL is not independent immutability assurance. These rows
are not automatically eligible for external AI egress.

## Synthetic DNS enrichment (ADR-0047)

DNS query names are sensitive metadata even when synthetic. They can show what a
client tried to reach. [ADR-0047](adr/ADR-0047-synthetic-dns-enrichment.md) approves
a narrow, off-by-default path; everything not listed here stays prohibited.

- **Purpose.** Show analysts which synthetic name a lab device resolved before a
  connection, and flag names outside an administrator-approved domain list (DNS-001,
  an investigative signal, never proof of compromise or a basis for any device action).
- **Source.** Hand-authored synthetic `dns.log`-shaped fixtures only. Zeek's DNS
  analyzer, SNI, live capture and real or customer DNS are not accepted.
- **Default.** Off. Both the workspace switch and the per-sensor opt-in must be set by an
  administrator. When either is off the API refuses and stores nothing.
- **Field allowlist.** `ts`, `uid`, `id.orig_h`, `id.resp_h`, `id.resp_p`, `proto`,
  `query`, `qtype_name`, `rcode_name`, `answers` (IP literals, at most 8). The source
  port, transaction id, TTLs, flags, free-text answers (CNAME targets, TXT) and any other
  key are rejected. No packet payload is read, stored or forwarded.
- **Name guard.** A query must end in `.test`, `.example` or `.invalid` (reverse
  `in-addr.arpa` / `ip6.arpa` only for PTR) and is normalized (lower case, IDNA, at most
  253 characters). A real-looking name is rejected row by row and not echoed.
- **Classification.** Stored names, answer addresses and approved domains are sensitive
  operational metadata with the same tenant, access, log and export boundaries as
  network events. They are not eligible for external AI egress. Logs and audit rows hold
  counts and identifiers, never names.
- **Access.** Analyst and administrator only for names (viewers receive 403, also for
  `observed_names` on event detail, which is analyst-only). Only administrators change
  the switches and approved domains. Every change is audited.
- **Retention.** `dns_observation_days` (1 to 3650 days, empty and disabled by default)
  is part of the retention policy and its audit trail. Removing expired observations,
  alerts that reference them, receipts and restore coverage is not implemented yet and is
  an open follow-up. Until then, stored synthetic rows remain for the life of the lab
  database. Application retention does not prove backup erasure.
- **Not claimed.** Process, executable, user, device-internal telemetry, intent, or that
  a name is malicious.

## Synthetic passive identity (ADR-0048)

Hardware addresses and the addresses they hold are sensitive operational metadata even when
synthetic: they show which device sat where and when.
[ADR-0048](adr/ADR-0048-synthetic-passive-identity.md) approves a narrow, off-by-default path;
everything not listed here stays prohibited.

- **Purpose.** Let a human see that an approved hardware address moved or that two hardware
  addresses claim one address (ID-001, ID-002). Investigative signals, never proof of
  compromise or a basis for any device action.
- **Source.** Hand-authored synthetic DHCP lease and ARP rows only. Zeek DHCP/ARP analyzers on
  real traffic, switch tables, NAC feeds, active probing and any real capture are not accepted.
- **Default.** Off. The workspace switch and the per-sensor opt-in are administrator only and
  both must be set; a refusal stores nothing, not even an audit row.
- **Field allowlist.** `ts`, `uid`, `kind`, `mac` (synthetic `02:` locally administered prefix
  only), `ip`, `lease_seconds` (DHCP), optional `segment` slug (a consistency check, never
  authoritative). Hostname, client id, vendor class, FQDN, DHCP options and any payload are
  rejected.
- **Classification.** Stored hardware addresses, bindings and witness snapshots share the
  tenant, access, log and export boundaries of network events. They are not eligible for
  external AI egress; the evidence bundle, CSV and assistance projection carry no hardware
  address. Logs and audit rows hold counts and identifiers only.
- **Access.** Analysts and administrators read; viewers get 403 and, in the unified alert
  evidence, `macs_withheld`. Only administrators approve, revise or retire bindings; each
  change is audited and history is append-only.
- **Retention.** `passive_identity_days` (1 to 3650 days, empty and disabled by default) is a
  policy-level period in the retention policy and its audit trail. No purge consumes it yet:
  observations that are alert evidence are protected by restricted foreign keys, and expiry,
  fences and recovery for signal evidence are the F1c follow-up. Application retention does not
  prove backup erasure.
- **Not claimed.** A device's real identity, process, user, intent, or that a hardware address
  change is malicious.

### Synthetic external imports (F11; local lab only, external gate open)

Administrator-uploaded CMMS, NAC and LLDP files carry an asset tag, model, location label,
synthetic `02:` MAC, address, segment label, posture label and LLDP chassis and port. No person,
patient, owner or contact field is accepted (the whole file is refused), values are printable
ASCII, and nothing leaves the host. Values are rendered as text and exported with every cell
apostrophe-prefixed. Analysts and administrators read attributes; viewers get 403. Imported data
is descriptive and never changes identity resolution, severity or confidence. `external_import_days`
is a policy-level period with no purge yet. Application retention does not prove backup erasure.
See [ADR-0057](adr/ADR-0057-synthetic-external-imports.md).

## AI egress

External AI disabled by default. Before enabling: record provider/region, review data terms/retention, send minimum evidence, redact/pseudonymize, exclude PHI/real hospital metadata for MVP, log egress appropriately, and ensure provider failures do not interrupt detections.

## Privacy incident response

If actual personal/health data is accidentally imported: stop ingestion, restrict access, preserve only minimum incident evidence, notify owner, determine scope and legal/contract duties with counsel, securely remove unauthorized copies and document remediation. Do not make legal notification decisions from this file alone.


[Sensor visibility evidence](47-durable-sensor-visibility.md) stores enrollment,
server receipt/sequence references, gap/recovery/detection times, rule digest,
declared capture mode/segment and low-severity sensor investigation records.
These are sensitive operational metadata, not clinical state or device identity.
No payload, reported device internals or new egress is added. Tenant/access/log
controls and retained MG-066 deletion/retention requirements apply; none of these
rows is automatically eligible for external AI. OpenAI credentials may be used
only if explicitly supplied for this repository and existing AI review gates pass.


[Normalized event access](48-normalized-event-read-api.md) is analyst/admin only.
It exposes existing approved synthetic operational facts, exact time/counters and
stored historical identity references, not original input or credentials. Viewer
alert summaries must not reuse this raw-detail DTO. Cursor signatures are scoped
pagination proofs, not authorization credentials. Reads do not enable AI egress;
existing metadata sensitivity, retention and deployment review gates still apply.

[Typed investigation reads](50-typed-investigation-read-api.md) expose approved
selected evidence to viewer/analyst/admin, including original synthetic endpoint,
rule, source/identity/policy refs and sensor receipt/recovery facts. These remain
sensitive operational metadata. Full normalized-event detail stays restricted;
raw input, counters/history, credential/hash/lease fields and arbitrary rule JSON
are excluded. No read enables provider egress or changes the repository-specific
OpenAI credential policy. Retention/pinning/deletion remain MG-066 requirements.

[Human investigations](51-human-investigation-workflow.md) add bounded plain
notes, titles/summaries/reasons, author-name snapshots, assignee profiles,
before/after human disposition, typed attachments and keyed intent proofs.
These are sensitive operational metadata. Keep synthetic-only/no-PHI guidance
and encode all human strings in the UI. All roles may read owned approved case
annotations; only analyst/admin write or browse the bounded active assignee
directory. Viewer sees only the selected assignee's minimal profile. Audit
metadata excludes note bodies and raw requests. No new external request,
provider key or AI egress is added; repository-specific credential and enablement
gates still apply. Immutable human records/receipts require the retained MG-066
entity-specific retention, evidence pinning and deletion design before release.

## Selected CSV copies

[Checkpoint95](95-selected-metadata-csv-api.md) exposes only selected approved
event/incident summary columns to analysts/admins in the authenticated tenant.
CSV still contains sensitive operational metadata, despite synthetic_lab labels.
No file/job is retained server-side, and audit stores only minimized hashes/counts
with actor/request provenance. A prepared receipt does not prove delivery or
local deletion. Browser delivery remains pending. [R-030](12-risk-register.md)
tracks copied-file handling and external spreadsheet reinterpretation. This flow
does not authorize PHI, production captures, external AI egress or a future
non-synthetic deployment; existing privacy/retention/release gates still apply.

[The CSV UI](96-selected-metadata-csv-ui.md) keeps content in the preparation
call's lifetime and an ephemeral Blob URL; it does not put CSV into query caches,
component state, local storage or session storage. Current-page/session boundaries
and canceled late replies prevent an earlier view from requesting a later file.
The browser download creates a local copy outside application retention control.
Labels and copy guidance preserve synthetic scope and text-marker limitations;
R-030 remains open. Audit exposes only minimized counts/hashes and provenance,
never selected IDs, CSV or original notes/credentials. No external AI, production
traffic or additional collection is enabled.


The [formatted-note UI](100-safe-formatted-note-ui.md) retains the exact synthetic
human source and explicit representation. Omitting HTML/images from presentation
does not erase them from the original annotation; the source disclosure remains
subject to the same authorized note read. Links become noninteractive text and
media nodes do not fetch resources. There is no upload, external provider request,
new telemetry/data class or retention exemption. The actual targeted browser
no-egress/safe-rendering checks pass; production/privacy release gates remain.


## Local standards projections

[Checkpoint105](105-ocsf-ecs-integration.md) adds local OCSF/ECS conversion of
reviewed synthetic canonical metadata. The retained namespace preserves original
addresses and tenant/sensor/source/event/configuration references. Its sensitivity
is unchanged: a standard format is neither anonymization nor permission to
forward data. It is not the minimized AI BundleFacts interface. No payload,
patient data, credentials or unrestricted human text is added. MG-084 must apply
actual tenant selection, disclosure/destination approval, audit and retention
controls before delivery; provider governance remains a separate requirement.

## Approved local synthetic SIEM copy

[Checkpoint112](112-local-siem-receiver.md) actually sends only the packaged
reviewed metadata-v1-normal fixture to the user-approved HTTPS127.0.0.1:9200
index. No application-database/customer/patient data or packet payload is selected.
The copied addresses/times/identifiers remain sensitive operational metadata,
not anonymized data. Exact source readback and indexed clocks/counters, limited
create_doc/read scope, real401/403/CA negatives and idempotent replay are verified.

The client reads named private key/CA files outside Git; no bootstrap password
or CA private key is read by the sender. Same-user ACLs do not isolate processes.
Private durable intent/result receipts contain hashes/counts/clocks/outcome, no
body/key. Runtime0400 Linux secret files are read-only. A7-day API key and30-day
certificate require deliberate rotation. Local Docker index/volume and operator
receipts are separate copies: application retention does not prove their erasure.
Full MG-066/102/103 lifecycle, general MG-084 tenant-authorized application export,
MG-111/R-033 image remediation and independent release gates remain. No live AI.

## Rejected CLI values and application export

[Checkpoint 114](114-siem-cli-disclosure-boundary.md) prevents rejected argument
values from appearing in the fixture sender's CLI error output. Full documented
flags are required. Its existing credential-file and reviewed-fixture restrictions
remain; no key, metadata body or application selector is accepted in arguments.
The [application export proposal](mg084-application-export-plan.md) identifies
stored synthetic events as a distinct source requiring explicit field/tenant/
consumer/destination/retention approval. CSV permissions and local protocol tests
do not provide this authority. No application data is disclosed by this change.
