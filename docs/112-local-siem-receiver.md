# Checkpoint112: Actual approved local SIEM receiver

Status: actual local fixture delivery and Compose setup verified; image release
gate fails16 HIGH findings. Full retained application acceptance remains open.
Base025fa7b. MG-084; FR-007/020, NFR-003/004/010; extends the explicit local scope
in [MG-084-D1](mg084-local-elasticsearch.md) and
[ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md).

## Current observations and ownership

The previous goal turn is progress: recovery and implementation commits6b917c7,
2ecf854 and025fa7b, actual13-service readiness,1014 backend/337 client and scoped
10-browser passes. Goal remains active with every retained feature/release gate.
Read AGENTS, state, roadmap, environment skill/setup/ADR-0011, existing sender,
private-file contract and exact approved receiver runbook before this increment.

Current Docker29.9.3 has only the healthy developer/test PostgreSQL containers and
an unrelated Cable Mongo container. The latter is untouched. No Elasticsearch
image/container exists; port9200 is unused. C has88GB free, D40GB. The independent
Sol High chat's actual current state is inactive/completed, not a live job.
Primary now executes this already authorized receiver increment sequentially.
Do not duplicate it if the other chat resumes; read the current primary ledger.

Official Elastic documentation currently lists Wolfi9.5.6 and supports the
existing Docker engine. Recheck exact pulled digest, actual runtime/config and
security evidence; a successful pull alone is not acceptance.

## Implementation and verification plan

1. Pull official Wolfi9.5.6, record immutable digest/architecture; preserve all
   existing containers/volumes and credentials. No shared Docker reset or prune.
2. Create dedicated owned local private storage outside every Git checkout,
   checked by existing ACL/no-link helpers. Generate dedicated CA and server
   IP-SAN127.0.0.1 certificate using that pinned image. Store bootstrap password
   and later limited API key privately; never print values or supply in commands.
3. Start an owned labelled1GiB single-node container on127.0.0.1:9200 only, with
   explicit verified HTTP TLS/security, no enrollment/ML/GeoIP downloads, private
   bootstrap password file and dedicated persistent data. Never expose transport.
4. Over verified TLS, create the exact closed mapping and a key with no cluster
   privileges, only create_doc/read on mediguard-synthetic-ecs-v1. Preserve source
   fixture/time/digest semantics and original durable intent/result behavior.
5. Execute actual unauthenticated/bad-key/untrusted-CA/least-privilege negatives;
   sender201+exact readback, replay409+exact readback, one document and exact clocks/
   counters/private receipts. Do not substitute simulated HTTP for live checks.
6. Obtain image component/SBOM/advisory evidence, retain all findings, rerun changed
   checks and core service readiness, update docs/traceability/state and commit.

This is the authorized fixture-only local demo. General application-data SIEM
export, external destinations, provider enablement, clinical/device control and
all retained MG-075/099/107/109/capture/independent/full release gates remain.
No guarantee of zero error or production/compliance acceptance follows.

Sources checked for this increment:
[Docker setup](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-elasticsearch-docker-basic),
[file-based configuration](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-elasticsearch-docker-configure),
[certificate generation](https://www.elastic.co/docs/reference/elasticsearch/command-line-tools/certutil).

## Observed setup failures and corrections

Official image pull passes91.51s; immutable amd64 digest is
sha256:592bd996ac90ef6386646821ae38970c31fb82c670b31b5f181520f82d27dd9b.
Dedicated CA/server generation each exits0 (9.47s/9.39s), with retained hostname
resolution warnings in network-none helpers. Actual certificate acceptance still
requires verified TLS, not exit codes alone.

First receiver fails because Windows bind mounts present the protected bootstrap
file as mode777; Elasticsearch correctly rejects it. Do not weaken that check.
Copy only bootstrap password/server key/certificate through in-memory tar/stdin
into a dedicated owned Linux volume: directory0700 and files0400, UID1000. CA
private key stays on the host. One root helper exits1 after securing ownership;
root without DAC override cannot traverse the resulting0700 directory for its
verification. Actual runtime UID1000 verifies all modes and exact source hashes.
No repeat copy or broader capabilities are required. Preserve both observations.

Second receiver stays running with zero restarts and serves verified HTTPS401
inside the container, but host publication times out on the internal Docker
bridge. Preserve that native negative. Recreate only the owned receiver/network
using a dedicated standard bridge, keeping data and secret volumes. Host publish
remains127.0.0.1:9200; transport stays loopback and now uses full certificate-
verified TLS to resolve its observed security warning. This bridge is not a
claim of outbound-network denial. GeoIP/ML/enrollment remain disabled; only the
explicit packaged fixture is eligible for the sender. No unrelated service changes.

The first pinned scanner controller times out660s without a report. Its actual
container is confirmed absent before retry. Current vulnerability DB downloaded
successfully (updated2026-11-17T13:00:16Z), but no Java index exists. The exact
stalled-analysis cause is not established. A separate bounded15m retained Java
index download provides inspectable terminal evidence before the next complete
scan. No finding, threshold or scanner is waived.

## Actual live qualification

The approved receiver runs9.5.6 with Basic license. Complete first qualification
passes27.86s: trusted TLS works, unauthenticated/bad-key requests401, untrusted CA
rejected, closed index created, limited seven-day key written privately, actual
sender201/exact readback and replay409/exact readback. Effective privilege query
confirms create_doc/read only on the exact index, no cluster or other-index
privileges. Real overwrite/delete/other-index-create/cluster-monitor attempts403.
The original source remains exactly equal after these negatives; count is one.
Indexed date_nanos source/receive clocks and counters are exact. Two private
durable intent/result pairs match fixture/content hashes and expose no body/key.
This is actual Elastic, not MockTransport or an application-data export claim.

The first operational Python invocation failed to import the repository scripts
before any network/credential action; invoking via runpy from the root fixes that
harness path. No application source changes. The Compose comparator initially
expected a numeric JSON memory limit; Compose emits the exact byte count as a
string. Correct that comparison and separately verify the actual Docker runtime
integer limit, without changing the1GiB setting.

[Standard Compose](../infra/siem/compose.yml) now pins the exact image and matches
all qualified explicit settings. An actual owned-container recreation preserves
both external volumes and moves management to project mediguard-siem-demo.
Final native qualification105.53s: same immutable image, actual1GiB/one CPU,
capabilities dropped/no-new-privileges, only127.0.0.1:9200 published, read-only
private Linux secrets, trusted TLS401 and the existing private API key still
works. Third real sender run verifies409/exact original readback, one record and
one additional durable receipt pair. Existing source/data/passwords are preserved.
Compose never deletes or silently recreates the external data/secret volumes.

The Java-index retry exposes an actual1GiB tmpfs ENOSPC, not an application error.
Retain its exit1/OOM-false state and log. A dedicated owned disk temporary volume
resolves it: download exits0, Java index updated2026-11-17T00:59:10Z. Complete
vulnerability and CycloneDX scans now run sequentially, network disabled, both
fresh DB hashes pinned,20m analysis budget and retained container state. No scan
result or image acceptance is claimed until those jobs actually finish.

## Local operation

This host is provisioned. The client credential/CA directory is
D:/personal/mediguard-siem-private-112, outside Git, protected by house owner ACLs.
No credential value belongs in chat, source, commands or the application .env.
The API key expires after seven days; the lab CA/server certificate after30 days.
Rotation must preserve private receipts and revoke only the old owned key.

```powershell
docker compose -f infra/siem/compose.yml up --detach --pull never
docker compose -f infra/siem/compose.yml ps
uv run --locked --offline --all-packages python -m scripts.siem_demo `
  --private-dir 'D:/personal/mediguard-siem-private-112' --authorize-local-synthetic
```

The command explicitly sends only the packaged approved fixture and reconciles
its existing create-only document. A fresh Docker engine must first provision the
dedicated external network/data/secret volumes and TLS/bootstrap/limited key using
[the runbook](mg084-local-elasticsearch.md). Windows bind mounts cannot substitute
for the required0400 Linux password file. Never disable TLS/auth to start an empty
or unprovisioned environment. Receiver image signing/full release and general
application-data forwarding remain separate gates.

## Final image/security assessment and remaining gate

The complete pinned scanner jobs both exit0, OOM-false,978.69s total. Actual
findings:16 HIGH,12 MEDIUM,0 CRITICAL/LOW/UNKNOWN;28 occurrences across10 CVE IDs.
This FAILS the image release gate and is tracked as MG-111/R-033. No finding is
waived because a module is unused or a receiver is loopback. Scanner success is
not a zero-advisory result. No hostile exploit/DoS payload is executed.

CycloneDX1.7 contains1030 components and all10 finding IDs. It passes the four
unchanged official schemas with the installed pinned Ajv/formats validator; an
otherwise identical missing-component-name control fails. Validation1.71s.
The evidence binds the exact saved-image manifest digest through its native
amd64 descriptor/config SHA and19 ordered layer identities. Docker29's runtime
manifest ID differs from Trivy's configuration ID; comparing those directly was
an incorrect verifier assumption. SBOM repeated layer properties are unordered,
so their full multiset is checked while config/report layer order remains exact.
No schema, identity match or source-of-truth boundary is relaxed.

Both vulnerability and Java index DBs remain byte-identical across both offline,
network-none scans. Vulnerability DB updated2026-11-17T13:00:16Z; Java index
2026-11-17T00:59:10Z. Vulnerability report SHA256:
da27d354603fbe980917ac6fb6123385065b396dd37f12342bbeb364330d68d6.
SBOM SHA256:
cb8ae74abd906e301b9a0555561a24095fcca6ffb3bcf78218b8f02d16c20650.
Complete reports, DB hashes and retained terminal states are in checkpoint112-
siem-scan-retry.json and its report directory, not a truncated finding list.

The running analysis was observed reading30.97GB from a902MB Windows-bind archive.
An independent Linux staging copy preserves the archive and both DB hashes;
original analysis finishes before any cancellation or storage switch. Its SBOM
also finishes, so no duplicate scan is launched. The staged public Linux input
volume is retained for subsequent remediation; no performance improvement is
claimed without using/measuring it. Original failed and slow observations remain.

| Component | Installed | Scanner-reported fixed | Severity | Occurrences |
|---|---|---|---|---|
| com.fasterxml.jackson.core:jackson-core | 2.22.2 | 2.18.11, 2.21.7, 2.22.3 | HIGH | 2 |
| com.fasterxml.jackson.core:jackson-core | 2.22.2 | 2.21.7, 2.22.3, 2.18.11 | HIGH | 2 |
| com.fasterxml.jackson.core:jackson-databind | 2.22.2 | 2.18.11, 2.21.7, 2.22.3 | HIGH | 2 |
| com.fasterxml.jackson.core:jackson-databind | 2.22.2 | 2.21.7, 2.18.11, 2.22.3 | HIGH | 2 |
| com.google.guava:guava | 32.0.1-jre | 33.7.2 | HIGH | 4 |
| com.google.guava:guava | 33.4.0-jre | 33.7.2 | HIGH | 3 |
| com.google.guava:guava | 33.4.8-jre | 33.7.2 | HIGH | 1 |
| glibc-2.44 | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |
| glibc-2.44-locale-posix | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |
| io.opentelemetry:opentelemetry-api | 1.62.0 | 1.67.0 | MEDIUM | 2 |
| io.opentelemetry:opentelemetry-api | 1.64.0 | 1.67.0 | MEDIUM | 1 |
| ld-linux-2.44 | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |
| libcrypt1-2.44 | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |
| org.apache.commons:commons-lang3 | 3.9 | 3.18.0 | MEDIUM | 1 |
| org.apache.logging.log4j:log4j-api | 2.25.4 | 2.25.5, 2.26.1 | MEDIUM | 1 |
| org.jline:jline-reader | 3.21.0 | 4.3.1, 3.30.15 | MEDIUM | 1 |
| posix-libc-utils-2.44 | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |
| posix-libc-utils-bin-2.44 | 2.44-r10 | 2.44-r16 | MEDIUM | 1 |

Primary verification confirms Jackson core/databind2.22.3 fixes the four reported
Jackson advisories. Google Guava33.7.2-jre release notes identify the corresponding
memory-allocation fix. These are candidate version facts, not Elastic-supported
binary compatibility, runtime reachability or a not-affected disposition. Elastic
9.5.6 release notes describe a core Jackson update; the scanner's actual vulnerable
bundled occurrences remain authoritative for assessment and must not be hidden.

Sources:
[FasterXML numeric parsing advisory](https://github.com/FasterXML/jackson-core/security/advisories/GHSA-p6pp-m3f8-5c89),
[FasterXML token bound advisory](https://github.com/FasterXML/jackson-core/security/advisories/GHSA-7hhh-6rmp-j9qf),
[FasterXML type cache advisory](https://github.com/FasterXML/jackson-databind/security/advisories/GHSA-wv8q-qhhj-9h54),
[FasterXML reference completion advisory](https://github.com/FasterXML/jackson-databind/security/advisories/GHSA-cxp5-3px4-pw24),
[Google Guava release](https://github.com/google/guava/releases/tag/v33.7.2),
[Elastic release notes](https://www.elastic.co/docs/release-notes/elasticsearch).

Next MG-111: inspect exact bundled locations/closure, prefer a supported vendor
patch or a reproducible compatible build, preserve modules/features, re-run the
full same-DB scans/SBOM and actual TLS/key/replay/data-preservation gates before
promotion. Do not swap/delete libraries merely to turn the scan green.
General MG-084 application-data selection/auth/audit, MG-075/099/107/109, capture,
complete native/browser/fresh-machine/independent/customer release remain.

## Final scope review

Compose is the only new runtime configuration. No application code, migration,
dependency version, .env or stored user credential changes. The standard probe
uses verified TLS and requires unauthenticated401, with no credential in its
command, and becomes actually Docker-healthy in97.04s after a data-preserving
Compose recreation. Same-user private
file permissions are not process isolation. No signer/conformity/production claim.
Final source/private/stash/config/link/secret and service checks are recorded in
checkpoint112-final.json and checkpoint112-handoff.json before the local commit.


Five owned terminal scanner/helper containers are removed only after their full
logs and exit/OOM state are archived. The owned public temporary volume is removed;
receiver, application databases, private/data volumes, source archives/reports and
verified public Linux input volume remain. No prune/reset, credential erasure or
unrelated container stop. All13 core readiness checks pass5.05s during the scan;
recorded worker6284 and its child22956 remain live, with failed0 and explicitly
partial detection coverage in its existing log. Final fresh readiness follows.

Both user-requested05:00 Asia/Calcutta resumptions remain ACTIVE with unchanged
cadence/targets. Their prompts are updated through the app automation action,
not raw file edits: primary owns receiver/MG-111, side performs independent
MG-084 contract/test planning from its isolated checkout and reads current
primary state first. This prevents duplicate receiver/provision/scan work after
an idle-chat resume. Scheduling cannot reset usage limits or duplicate active runs.
