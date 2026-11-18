# Checkpoint113: Isolated Guava remediation candidate

Status: direct replacement evaluated and rejected at the compatibility gate.
No candidate image or runtime promotion; MG-111/R-033 remains open.
Base8722457. MG-111/084/064/065, R-033; NFR-004/010. Preserve the complete
retained feature ledger. Prior turn is progress: committed112, actual receiver/
Compose/TLS/key/replay qualification and complete failed image assessment.

## Read-only findings and scope decision

Read AGENTS, current state/roadmap/backlog, implementation/environment/release
skills, current immutable Compose, private boundaries and complete112 reports.
Actual developer/test databases and the local receiver remain healthy; Cable
Mongo is untouched. The remote official9.5.6 tag still resolves to the same592bd996
manifest. Official release notes/security updates do not supply a newer fixed
receiver image. No vendor-supported fix for every bundled occurrence is inferred.

Seven ordinary Guava JARs occur in identity-provider/inference/security/watcher,
ESQL GCS/gRPC and repository-GCS modules. Separate Parquet bundles contain shaded
Jackson and an Iceberg bundle contains relocated Guava. Those cannot be fixed by
replacing an unrelated top-level JAR. All28 findings remain in scope.

The evaluated isolated candidate uses publisher Guava33.7.2-jre and its documented
failureaccess1.0.3 dependency for the seven ordinary copies only. Preserve every
module and all other files. This is a derived compatibility experiment, not an
Elastic-supported distribution or a release waiver. Leave the actual receiver,
Compose pin, data, key, certificates and app services unchanged throughout.

## Gates before any promotion

1. Lock exact public publisher artifact bytes and toolchain. Inventory original
   JAR/dependency paths, hashes and module descriptors, not just Maven labels.
2. Compare old/new public binary APIs with a pinned standard tool and the actual
   bundled JDK; do not ignore missing classes or incompatible changes. Retain any
   failures. A green API check is not full receiver behavioral compatibility.
3. If supported by observed compatibility, build a fresh allowlisted, network-
   disabled Docker context with explicit replacements/dependency closure. Verify
   unchanged module/file closure outside the declared upgrade and retained license
   notices. Do not delete modules or edit version metadata to hide findings.
4. Exercise normal bounded Java behavior and actual isolated receiver startup,
   auth/TLS/key/fixture create/readback/replay/negative and recreation gates.
   No hostile exploit/DoS samples or application-data disclosure.
5. Run complete same-DB scans/SBOM with validated image identity. Expected targeted
   reduction is only the seven ordinary Guava occurrences, not all16 HIGHs.
   Every shaded/OS/other advisory and full release requirement stays open.
6. Record actual static/security/preservation evidence, update docs/traceability/
   state and commit completed checkpoint work. No runtime promotion before all
   relevant acceptance, and no new data destination or API-key discovery.

Primary sources:
[Google release and runtime dependency](https://github.com/google/guava/releases/tag/v33.7.2),
[japicmp releases](https://github.com/siom79/japicmp/releases),
[Elastic release notes](https://www.elastic.co/docs/release-notes/elasticsearch).

## Actual input verification

All three public input artifacts are locked below. Guava and japicmp publisher
SHA256 sidecars match. failureaccess has neither SHA256 nor SHA512 sidecar, so
its publisher OpenPGP signature is verified against the public maintainer-profile
fingerprint, with SHA512 signatures and no expired/bad/revoked status. japicmp's
signature is verified too. Public keys come from the documented maintainer's
GitHub profile API; no Web-of-Trust certification is claimed. No global keyring,
private key, credential store or provider environment is used.

The first signing operation is not executed when automatic approval review hits
a usage limit; it is retried through approval after the reset. Public import then
returns nonzero because Git's GPG tries to launch a Unix agent path on Windows,
although the public key is imported. Public-only verification with agent autostart
disabled succeeds; no private-key agent or weakened signature check is needed.

| Input | Bytes | SHA256 |
|---|---|---|
| guava-33.7.2-jre.jar | 3057659 | b530942257fb935f8b2cfaa5f8eb5bd59c555fd8e8d01b8ce98912e077ea606c |
| failureaccess-1.0.3.jar | 10763 | cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb |
| japicmp-0.26.5-jar-with-dependencies.jar | 5737932 | c2d19b6c11edbfe2d5b200ae2af1bf96db342b3a5de47ff36ddc243f2a58c828 |

Publisher signature fingerprints:

- failureaccess: BDB5FA4FE719D787FB3D3197F6D4A1D411E9D1AE, public profile cpovirk.
- japicmp: FFFD810FFFDE203D5FA27263BEABCFBEE059E4E5, public profile siom79.

These establish the evaluated artifact bytes, not compatibility or Elastic support.

## Actual compatibility gate

The unchanged9.5.6 amd64 image supplies the actual JDK. Every comparison runs
network-none, read-only, capabilities dropped, no-new-privileges,1GiB and no
application/private volumes. japicmp0.26.5 uses PROTECTED/public visibility,
all packages, error-on-binary-incompatibility, and no missing-class ignore flags.
All13 original JARs are hashed: seven Guava plus six failureaccess copies collapse
to exactly four byte-distinct artifacts, matching the four comparisons below.

| Existing artifact | Replacement | Tool exit | Incompatible classes | Driver seconds |
|---|---|---|---|---|
| guava32 | Guava33.7.2-jre | 1 | 37 | 4.48 |
| guava33 | Guava33.7.2-jre | 1 | 35 | 4.36 |
| failureaccess101 | failureaccess1.0.3 | 0 | 0 | 2.0 |
| failureaccess102 | failureaccess1.0.3 | 0 | 0 | 2.05 |

All four containers are terminal/OOM-false. Both dependency comparisons pass.
Both Guava comparisons fail, with reported superclass/method/field/constructor
changes, including serialization superclass changes, methods becoming final and
removed PublicSuffixPatterns fields. Keep the full XML/stdout, not selected
favorable changes. Source proof is checkpoint113-api-proof.json and api-checks.json;
XML hashes bind each result. The collection driver's exit0 does not mean the
failed comparisons passed.

Executor decision: reject the uncoordinated JAR replacement path under this gate.
No Dockerfile/candidate is built and no original library/module/Compose pin is
changed. This is a conservative library compatibility assessment, not evidence
that an actual Elasticsearch runtime invocation failed. Inheritance, Beta APIs,
serialization and real consumers need review in a coherent vendor/source rebuild;
do not silently exclude them or claim every reported change is exploitable.
A wrong acceptance could introduce linkage/serialization faults; a wrong rejection
could delay a viable coordinated update. Authentic signatures alone resolve neither.

MG-111 still requires a supported publisher backport or a reproducible coordinated
receiver/module build, full dependency/module preservation, relevant behavior/
linkage tests, real TLS/key/replay/data parity and full same-DB scans/SBOM before
promotion. All28 original findings remain, including shaded Parquet/Iceberg,
other Java and OS dependencies. No exception or not-affected disposition is added.

## Restored current development environment

At resume, Docker reports all four existing containers stopped since17:14-17:15Z
on17 November; the stop's cause is not established. Their identities and persistent
volumes remain. Only the three recorded MediGuard containers are started, with
same IDs/mounts and unchanged .env/.env.test/private demo bundle. All become
healthy81.99s, without restore/reseed/recreation. The isolated test DB's tmpfs is
intentionally ephemeral. Cable Mongo remains stopped and untouched.

Core doctor initially fails API/live/schema/web. Recorded native PIDs and the two
app listeners are absent. Existing project API, worker-follow and web commands
restart under pinned Node24.22.2/Python3.13.18 with hidden windows and existing
configuration. All13 readiness checks then pass37.09s. Current parent PIDs are
API17480, continuous worker15336, web21680; verify actual identity before any stop.
No new migration, bootstrap, credential, application source or dependency change.

The independent side chat completes0e84539 with two isolated MG-084 contract/test
files; integration remains separate after this checkpoint. It operates no receiver
or image. A fresh actual CLI canary probe finds unknown argument values echoed to
stderr; this is recorded for the next source fix, not mixed into image assessment.

## Completion and next work

This checkpoint completes artifact verification and the rejection decision, not
image remediation or application/release acceptance. Final preservation and13 current readiness checks pass. Generated inventory
contains737 paths;549 document links resolve, eight protected config/fixture/lock
files and three Zeek patch hashes are unchanged. Standard unchanged secret
detectors scan seven changed files with zero findings. Full application
regressions are not repeated for unchanged app source.
Next: integrate/review the independent disclosure boundary work and fix the
reproduced CLI output leak; continue MG-111's coherent build path and every retained
feature/release requirement. External AI and general application-data disclosure
remain disabled/unapproved. Do not mistake a stopped candidate for a solved gate.

Final preservation: all three original containers are healthy with original IDs/
mounts. Original private key verifies exact fixture readback and count1. Three
private application hashes and the user stash match the recorded baseline. All
four terminal comparison containers are removed only after state/XML/log evidence
is retained. A Windows path-separator assertion initially stops cleanup before
any deletion; resolved artifact-directory containment then verifies and succeeds.
