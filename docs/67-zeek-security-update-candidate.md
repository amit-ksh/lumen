# Pinned Zeek security-update candidate

Status: scoped candidate patch/assessment verified; vulnerability gates remain failed. Based on checkpoint66 commit82f95d2.
Issues: MG-060/064/065/107, TH-013, R-029; ADR-0010/0020 unchanged.

## Confirmed problem and inspected surfaces

The original immutable Zeek9.0.1 image has an actual146 HIGH/CRITICAL finding
snapshot. Read-only package dependency inspection confirms libnode115 directly
depends on node-undici; simulated removal also removes the library Zeek links.
Do not force-remove it or leave broken dependencies to hide scanner results.
Reviewed release/threat/privacy/quality instructions, current runtime/profile/
verifier/tests, original report summary, live Docker context/services and prior
triage. No packet, payload, host NIC or application/customer data is provided.

Public signed Debian index refresh in a disposable image succeeds. Exact upgrade
simulation finds five updates with no installs/removals: apt3.0.4,
libapt-pkg7.0=3.0.4, python3-git=3.1.44-1+deb13u1,
tzdata=2026f-0+deb13u1 and zlib1g=1:1.3.dfsg+really1.3.1-1+deb13u1.
No candidate update exists for installed libnode115/node-undici. First attempt
with all capabilities dropped fails APT user-switch operations; builder-only
CHOWN/SETUID/SETGID/DAC_OVERRIDE permits metadata simulation. It is not a runtime
privilege change. Actual logs: zeek-runtime-package-dependencies.log and
zeek-security-update-simulation-builder.log. Owned --rm containers exit.

## Small complete increment

Build a separate candidate FROM the original immutable image, applying only the
five exact versions with Debian signature/hash verification intact. No package
removal, feature/rule/profile/schema/app/fixture change. Pin requested versions,
reject held/unresolved dependency errors and preserve actual installed inventory.
Candidate runs nonroot; verification containers remain read-only, no network,
capability-free with existing memory/PID/time limits. Do not activate runtime
pins, refresh reviewed fixture manifests or claim release acceptance.

Use the existing bounded header constructors/container/output/analyzer/negative/
replay checks in a direct candidate experiment. Compare exact semantic metadata
and stable fingerprints with committed fixtures across fresh UIDs. No payload
sentinel, upstream archive/capture download or authorization retry. Save actual
candidate identity, packages, Dockerfile/base hashes and verification proof.

Export only this owned candidate image for the existing pinned Trivy scanner;
no Docker socket, repo/app data or credentials enter the scanner. Produce fresh
HIGH/CRITICAL report and CycloneDX SBOM, record database timestamp/digests and
actual remaining findings. A failed scan remains a release blocker. Preserve
the original report and runtime pin; no severity waiver/ignore/unfixed filter.
Run existing Zeek/output/cleanup tests, source secret/static checks, stage/review
and generated inventory, then commit the completed scoped patch/assessment.

This does not close the remaining Node-dependent vulnerabilities, separate
minimal source build, payload authorization, full native/live, remote CI,
independent review, app release or any retained P1/P2 gate. Continue independent
application work when genuinely externally gated actions remain.

## Actual candidate build and native parity

Build65912 terminal0: five upgrades, no installs/removals, dpkg audit clean,
Zeek9.0.1 unchanged. OCI index:
42f0e49ad330315d1d05ce37450a2c78d4f21bc961bbc2ceb63f3a28337f5c08.
Candidate user65532:65532; installed package count158 and all five versions
checked. Runtime/fixture pins remain byte-unchanged.

Native direct experiment27250 terminal0: four existing header/matrix replays
match committed semantic metadata and stable fingerprints; fresh UIDs differ;
strict analyzer/log inventory is identical; all three no-traffic startup negatives
reject configuration broadening. Fixed input PCAPs are removed only after owned
container cleanup. Proof: zeek-security-parity-dd77102863344fb2a488bb68f39d9110/
proof.json. No payload sentinel, arbitrary capture or upstream archive is used.

Existing profile/output/cleanup/catalogue/filter tests:26 passed0.46s; complete
Python lint/format220 pass. Unchanged app/browser/build evidence remains in the
previous checkpoint; no new combined app release pass is claimed.

Paired image archive export completes: base164883968 and candidate168317952
bytes, each with SHA256. Pinned scanner's initial128MiB temporary filesystem
cannot hold its132.76MiB database download and fails before producing a report.
This is an execution failure, not a vulnerability scan result. Driver21701 finishes
the same thresholds with bounded1GiB /tmp and2GiB memory; base refreshes public
DB, candidate/SBOM use that exact DB offline with hash/metadata equality checks.
No report is overwritten or suppressions/ignore-unfixed filters added.

Exact apt versions fail closed if signed repositories cease serving them; this
is a pinned package candidate, not a hermetic/byte-reproducible or signed release.
Full provenance/artifact retention and all remaining image/release gates remain.

## Completed paired assessment

Driver21701 terminal0 means scanner execution completed, not release acceptance.
Both HIGH/CRITICAL vulnerability gates exit1 against the exact same database,
updated2026-11-10T13:03:09.93195248Z. Metadata and DB hashes match across runs.

| Subject | HIGH | CRITICAL | Unique CVE IDs | Gate |
|---|---:|---:|---:|---|
| Original pinned image |185|8|101|Failed|
| Separate candidate |155|5|69|Failed|

33 logical package/CVE findings are removed and none introduced: python3-git29,
zlib1g2, apt1, libapt-pkg7.0 one. The older November5 146-finding snapshot is
historical; this same-current-DB comparison is the remediation evidence. Five
critical Undici IDs remain, with no Debian candidate fix. No finding is waived.

CycloneDX1.7 SBOM:159 components (image plus158 packages),284 all-severity
vulnerability records. All five updated package versions match its inventory.
SBOM generation exits0; that is not a passed vulnerability gate. The generated
[checked review](../infra/zeek/security-candidate-review.json) binds report/DB/
image/archive/Dockerfile/native-proof/SBOM digests and actual failed status.
Full local reports/SBOM/cache are in ignored
artifacts/zeek-security-scan-4f883cec96014855b7a5224974df5c8e. Original image-review,
runtime pins and generated fixtures remain unchanged. All owned containers exit.
No application data, Docker socket or credentials enter the scanner; candidate/
SBOM scans run offline. No image activation, push, deployment or release occurs.

Build command: `docker build --file infra/docker/zeek-security.Dockerfile --tag
mediguard-zeek:security-candidate .`. The Dockerfile has no COPY or app input.
Export exact images using docker image save --platform linux/amd64 into a fresh
dedicated ignored artifacts directory. Run the exact pinned scanner from the
checked review with --input, --scanners vuln --severity HIGH,CRITICAL --format
json --exit-code 1. Require an actual report; operational failures are not results.
Refresh DB on base, then use --skip-db-update --skip-java-db-update --offline-scan
with network none for candidate/SBOM, verifying identical DB metadata/hash.
Generate --format cyclonedx separately with all severities. Mount only that owned
public-image artifact directory, never the repository, private artifacts or
Docker socket. Existing container/inventory/records/fingerprints primitives
perform the fixed header parity and three no-input negatives; never refresh
reviewed fixture manifests to make a candidate pass.

Files inspected: runtime/profile/verifier/constructors/tests, package dependency
metadata and actual apt simulation, release/threat/privacy/quality/risk records,
base/candidate inventory, signed package update output, scanner help and reports.
Files changed: candidate Dockerfile, generated checked review, evidence/linked
risk/traceability/backlog/roadmap/sprint/release/setup documentation and inventory.
No app/schema/migration/lockfile/rule/fixture/CI pin or provider change.
Checks:26 existing native/catalogue/filter tests pass0.46s; Python lint/format220;
real build, package version, four native replay and three startup negatives;
fresh paired scans and SBOM above. Source/staged scan/doctor results are in state.
Full app/browser/build gates are not repeated for unchanged application source.

MG-107 remains open. A minimal compatible build without vulnerable optional
runtime dependencies is a future direction, not accepted assurance. The official
[versioned configure](https://raw.githubusercontent.com/zeek/zeek/v9.0.1/configure)
supports disabling JavaScript/auxiliary tools; any source acquisition must exclude
upstream captures/payload test inputs. Do not retry the rejected sentinel.
Combined scenarios, process/CLI lifecycle, native/live, remote CI/fresh-machine,
independent review, managed recovery and every retained P1/P2 gate remain.

Automatic approval review rejected the first documentation synchronization on a
usage limit, with retry11:01PM IST. No action executed. Normal review after that
time approves continuation; no bypass or permission weakening is used.

The user-requested local setup/test/dependency runbook is refreshed in docs29;
Make dev now includes the continuous worker and README names actual test tooling.

Checked review also binds the Git-normalized LF Dockerfile blob separately from
the exact as-built Windows input bytes; instructions/versions are identical.
Fresh locked Python and JavaScript audits both report no known vulnerabilities.
Current service doctor passes13 checks; final source scan/inventory is in state.

Final standard source/staged scan:533 text files/zero findings, driver88287
terminal0.539-path inventory is generated from Git index. All7 current runbook
PowerShell blocks parse without executing setup/migrations. Staged whitespace,
private-file ignore and exact owned-scope review pass. The scoped candidate/
assessment/runbook checkpoint is committed; MG-107/release remain open.
