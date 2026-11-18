# MG-084: local synthetic Elasticsearch delivery

Status: approved local fixture delivery and Compose recreation verified in
checkpoint112; image/full release and general application-data export remain.
This branch starts from checkpoint105, commit f1c754b. The primary chat owns
application integration and the complete local demo release gates.

## Current actual local receiver

[Checkpoint112](112-local-siem-receiver.md) provisions the explicitly approved
loopback Elastic/ECS endpoint with dedicated verified TLS and a private limited
API key. Actual201/readback,409/replay, one stored record, exact indexed clocks/
counters, private receipts and real403 permission negatives pass27.86s. Standard
Compose recreation preserves external data/secret volumes and key authority,
with a further exact replay105.53s. The former no-receiver and Docker-blocked
statements below are historical. Primary now owns this increment because the
independent chat is inactive; do not provision a duplicate receiver.

Windows password bind permissions777 are correctly rejected. Required runtime
files use an owned Linux volume,0400/UID1000, mounted read-only. Host client key/CA
remain owner-protected outside Git. Only127.0.0.1:9200 is published; transport is
loopback with full TLS. A standard dedicated bridge is required for this Docker
Desktop host publication and is not an outbound-denial claim. The API key
expires after seven days, CA/server after30. No key/secret value is in Git/chat.
Actual scan retains16 HIGH/12 MEDIUM occurrences, no CRITICAL;1030-component
CycloneDX validates. MG-111/R-033 block image release, with no waiver.

## Historical primary integration after host recovery

[Checkpoint111](111-synthetic-siem-sender-integration.md) imports the independent
sender, tests and mapping with exact code bytes. Current132 sender/adapter cases,
whole Python lint/format and strict156-source typing pass. The independent source
commit is1a8b174; primary application API/UI checkpoint2ecf854 is preserved.
The user reinstalled Docker and checkpoint110 restored its core databases and
point-in-time snapshot. Thus the disk/engine observations below are historical,
not the current blocker. No receiver/key/live-delivery evidence is inferred.
The independent chat's last observed status is inactive, with code committed.
Primary owns code integration; actual approved receiver work still needs execution.

## MG-084-D1: approved scope and disclosure decision

The user selected a local synthetic-lab demo and explicitly authorized provisioning
Elasticsearch at `https://127.0.0.1:9200`, ECS JSON, API-key authentication, with
credentials stored locally outside Git/chat. This extends
[ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md)'s pure adapter
for this destination only. It does not authorize another destination or data source.
Trace: MG-084; FR-007/020 and NFR-003/004/010. FR-018/019 and NFR-012 remain
requirements for any future application-data export; this fixture operator command
does not claim to implement those application resource/audit requirements.

Use the smallest direct operator path: packaged `metadata-v1-normal` fixture,
existing canonical normalization and ECS 9.2.0 adapter, one create-only document,
then exact source readback. The command accepts no uploaded event, arbitrary path
to event data, destination, tenant, sensor, index or authentication header. It
does not read the application database or expose a new API/UI. Fixed fixture
identity is synthetic lab identity, not an authenticated application tenant.
The fixture's receive time is explicitly synthetic and deterministic too.

No automatic forwarding, background job, alert severity changes, LLM, process
telemetry, packet payload, real capture or clinical action is introduced. General
application SIEM export still needs its own authenticated, tenant-scoped selection,
domain audit, privacy/security review and end-user acceptance. This command is
only the explicitly approved local fixture disclosure.

## Protocol, authentication and receipt contract

- Receiver: HTTPS loopback only. Verify its dedicated CA and IP SAN; minimum TLS1.2.
  No insecure TLS mode, proxy environment or redirects. Connection timeout3s,
  operation timeout10s, response bound32KiB, one connection and no automatic retry.
- Precreate index `mediguard-synthetic-ecs-v1` with
  [the mapping](../infra/siem/ecs-demo-index.json). ECS event clocks use `date_nanos`;
  counters/duration use signed longs. The retained `MediGuard` object is stored
  unchanged in `_source` and deliberately not indexed. It is sensitive metadata,
  not anonymized data. This supports the adapter's documented subset, not every
  possible ECS field.
- Provision a dedicated key with no cluster privileges and only `create_doc` plus
  `read` on that exact index. The sender never uses the bootstrap administrator.
  No index creation, overwrite, deletion or unrelated-index authority is granted.
  Keep `api-key.txt`, `http-ca.crt`, bootstrap secret and receipts in a private
  directory outside every Git checkout. House ACL/ownership, no-link, file-size
  and durable-write checks apply. Do not paste credentials into commands or logs.
- `PUT /{index}/_create/{id}?include_source_on_error=false` uses an ID derived from
  the fixed tenant/event identity and adapter version. Both201 and409 require
  `GET /{index}/_source/{id}` and exact JSON type/value agreement before success.
  A mismatch is an error. Repeating the same reviewed fixture cannot overwrite
  a document. Readback uses Elasticsearch's realtime document API, not a presumed
  search refresh. A failed call can have committed remotely; rerun to reconcile.
- Explicit invocation authorization is required on each run. A private, durable
  intent is written before network I/O and a separate result afterward, containing
  only destination, fixture/manifest/content hashes, counts, clocks and outcome.
  Neither receipt contains body, IP addresses or credential. If final receipt
  persistence fails, the command fails and the intent remains. These local files
  are operator disclosure receipts, not the application's tenant audit chain or
  an independent tamper-proof anchor.

Run with the repository's locked dev environment, from its root:

```powershell
uv run --locked --offline --all-packages python -m scripts.siem_demo `
  --private-dir 'C:/approved/private/directory' --authorize-local-synthetic
```

The example path is a placeholder, not a created directory or a credential.
The actual protected client directory is outside the checkout; checkpoint112
records its path and private provisioning. No raw key belongs in source or chat.

## Provisioning method and actual receiver acceptance criteria

Use the existing Docker Desktop engine; never reset/prune unrelated containers,
volumes or disk files. Reserve only loopback9200. Use a distinct owned container,
storage, labels and1GiB limit. Keep the primary database/web/API ports unchanged.
The official Wolfi9.5.6 image was selected from current Elastic documentation;
its download failed before completion. An immutable digest, running version,
image SBOM and security scan must be observed before claiming qualification.

Generate a dedicated CA and server certificate using the pinned image's
`elasticsearch-certutil`, with IP SAN127.0.0.1. Keep private keys in owned private
storage, never Git. Configure security and HTTP TLS explicitly; disable security
auto-configuration/enrollment, ML and GeoIP downloads. Use Basic license, single
node, loopback port binding and `ELASTIC_PASSWORD_FILE` for bootstrap only.
Create the closed index and least-privilege API key over verified TLS; save the
encoded key directly with the house private-file writer without displaying it.

Actual receiver acceptance must show: HTTPS unauthenticated401, rejected bad key,
untrusted CA failure, limited key unable to overwrite/delete/create another index,
successful sender201/readback, second run409/readback, exactly one stored document,
matching microsecond clocks/counters, and durable private receipts. Negative
protocol unit tests are not substitutes for these live checks. Preserve synthetic
state and revoke the application key before any eventual receiver teardown.

Official references:
[Docker setup](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-elasticsearch-docker-basic),
[secret file configuration](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-elasticsearch-docker-configure),
[certificate tool](https://www.elastic.co/docs/reference/elasticsearch/command-line-tools/certutil),
[create-only writes](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-create),
[create_doc privileges](https://www.elastic.co/docs/reference/elasticsearch/security-privileges).

## Observed checks and retained blockers

The initial sender test run failed collection because the implementation was
absent. After implementation,132 sender/adapter cases passed31.74s:18 sender
cases and114 existing adapters. Whole Python lint and formatting pass274 files.
Strict typing passes153 source/test files. The first narrow lint/type runs exposed
one long test line and incorrect test monkeypatch import references; both were
corrected without weakening checks. The final18 sender cases pass36.14s. Standard
secret detectors/filters scan the four new text files with zero findings. A
whole-repository secret scan was stopped after it did not finish; no whole-repo
secret result is claimed. Final documentation changes require their scoped scan.

During the official image pull, Docker returned HTTP500 and then reported unable
to start. Its backend log identifies no space on the system disk. Measured C:
free0 bytes; D: free40.7GB. No Elasticsearch container, volume or network was
created. Only this chat's old reproducible environments and mypy cache were
removed after absolute-path/reparse checks; source, private files and verification
records were preserved. Hardlinks limited the reclaimed space to about49MB.
The exact stalled image-pull process was cancelled without stopping another
process or restarting Docker/WSL. The parent chat was informed.

Read-only sizing found8.9GB of user-wide uv cache. Automatic approval review
rejected standard uv dangling-entry pruning because the shared cache is outside
this chat's cleanup scope and could affect other workflows. The user explicitly
approved the exact standard prune. It then waited on uv in-use protections held
by the primary API/worker and an unidentified separate `uv run .\\start.py` app;
no force flag was used and no cache entries were deleted. The user chose to free
at least5GB on C: directly. Only this chat's waiting prune process was cancelled;
other apps remain running. Actual free space must be measured before resuming
Docker/image work; an intention to free space is not completed recovery evidence.

Live SIEM delivery, image acceptance and every applicable release gate remain
open. Parent-owned application build/browser/native/capacity/recovery evidence,
Zeek MG-107/R-029, PostgreSQL MG-109/R-031, MG-099 and independent gates are not
waived by this local fixture work. No pilot/production/compliance claim is made.

## CLI output and application-source boundary

[Checkpoint 114](114-siem-cli-disclosure-boundary.md) rejects unsupported,
malformed and abbreviated options with a fixed error message; supplied values
are omitted. Use the full documented flags and keep credentials in the private
directory. The [application export proposal](mg084-application-export-plan.md)
requires distinct source/field/consumer approval before stored application data
can be sent. The fixture command does not accept event/tenant IDs, destination
overrides, document files or API keys in command arguments.
