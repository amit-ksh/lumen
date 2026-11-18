# Checkpoint 114: SIEM CLI output and disclosure boundaries

Status: local implementation and affected acceptance verified. Base b230bcb.
The local checkpoint commit is identified in Git history; no push or deployment.
Issues: MG-063/084; FR-007/018/019/020; NFR-003/004/006/010/012.
The [retained roadmap](28-implementation-roadmap.md), [privacy boundary](11-privacy-data-classification.md)
and [ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md) still apply.

## Scope and reproduction

Read AGENTS, implementation/environment/release skills, current execution ledger,
requirements, privacy, affected sender and every caller, existing SIEM/adapter/CSV
contracts and tests, manifests, quality workflow and migration inventory. Git was
clean after checkpoint 113. Review the independent 0e84539 increment: two new
files only, based on 8722457. Integrate its application-source proposal and
boundary tests with explicit provenance, without adding an application endpoint,
schema, dependency, permission, destination or live disclosure source.

The actual operator command accepted only its fixed reviewed fixture, but normal
argparse failure printed rejected option values. A generated synthetic canary in
an unsupported --api-key option reproduced stderr disclosure, exit 2, before any
private-file lookup or network access. No real credential was tested or printed.
Ten actual subprocess regression cases fail before the source fix, exercising
separate and equals syntax for application event/tenant selection, receiver URL,
document path and attempted key options. The ignored red evidence is retained.

## Smallest source change

Use Python 3.13 standard argparse with exit_on_error=False and allow_abbrev=False.
Catch ArgumentError and exit 2 with one constant message pointing to --help.
Unknown, incomplete and malformed options cannot echo supplied values. Exact
supported flags, help, explicit authorization, private-file checks, durable
intent/result, bounded TLS transport, fixed fixture/destination/index and exact
create/readback/replay behavior remain. No new parser abstraction or dependency.
Option abbreviations are deliberately rejected; documented full names work.

The integrated boundary tests cover rejected application scope and CSV authority
extras, failed intent (zero I/O), failed result persistence after simulated remote
commit (never success), and transport failure with an unverified private receipt.
Additional cases cover both CLI syntaxes, required values, abbreviated options,
boolean values, positional values and help. They use synthetic generated values;
HTTP mocks are unit evidence, not a live receiver qualification.

The [application export proposal](mg084-application-export-plan.md) keeps general
stored application-event disclosure approval pending. CSV role permission and
valid SourceContext do not grant egress authority. It identifies the unresolved
irreversible-send/revocation and durable completion-audit semantics. No proposal
or unit test satisfies those approval and native acceptance gates.

## Verification and completion

Actual verification on the integrated primary checkout:

- Red: ten actual subprocess cases fail on the original parser before the fix.
  Only generated synthetic values are used; no real key or receiver operation.
- Scoped: 186 SIEM, adapter and CSV contract cases pass in 51.81 seconds.
- Complete functional selection: 1,040 tests pass, 910 PostgreSQL/capacity cases
  deselected, zero failures/skips, 165.87 pytest seconds (168.80 driver seconds).
- Python lint passes; format checks 284 files; strict typing of all CI runtime/
  script sources plus the new boundary test passes 157 files.
- Actual valid CLI replay returns exit 0/verified_existing in 8.62 seconds. The
  original key verifies exact original source and count 1. One new private
  intent/result pair has the same run ID and verified outcome; no key/body is
  printed or recorded in public evidence. No new source or destination.
- Current service doctor passes all 13 checks in 2.40 seconds. Existing database
  volumes, receiver identity and application/private settings are preserved.

Final preservation verifies three original private application hashes, the user
stash and all three original container IDs/mounts/healthy states. Generated
inventory has 740 paths; 590 document links resolve, eight protected config/
fixture/lock files and three Zeek patch hashes remain unchanged. Full standard
secret scan checks 734 source/text files with zero findings. No secret filter or
scanner setting is weakened. Final documentation-only additions are rechecked
with the same detectors before exact staging.

Commands actually run include:

```powershell
.venv/Scripts/python.exe -m pytest tests/siem apps/api/tests/adapters apps/api/tests/test_export_contracts.py -q --junitxml=artifacts/checkpoint114-scoped.xml
.venv/Scripts/python.exe -m pytest -m "not postgres and not capacity" -q --junitxml=artifacts/checkpoint114-functional.xml
.venv/Scripts/python.exe -m ruff check apps/api apps/forwarder packages/contracts packages/runtime scripts tests
.venv/Scripts/python.exe -m ruff format --check apps/api apps/forwarder packages/contracts packages/runtime scripts tests
.venv/Scripts/python.exe -m mypy apps/api/src apps/forwarder/src packages/contracts/src packages/runtime/src scripts tests/siem/test_disclosure_boundary.py
.venv/Scripts/python.exe scripts/doctor.py --services
.venv/Scripts/python.exe scripts/check_secrets.py
```

Ignored artifacts checkpoint114-{red,scoped,functional,checks,live-cli,doctor}
retain actual results. The independent proposal's earlier 173-case result is
historical; the primary 186 and 1,040 results cover the integrated changed tests.
The existing API/DB/migrations/contracts, UI and production package dependencies
are unchanged. PostgreSQL/native browser/capacity, production builds and image
scans are not rerun for this operator-parser increment; their existing acceptance
and unresolved release gates remain. No new ADR/schema/migration is warranted.

The prior Docker recovery in [checkpoint 113](113-siem-guava-remediation-candidate.md)
preserves original container identities/data and restores all 13 readiness checks.
The [receiver image assessment](112-local-siem-receiver.md) still fails with 16
HIGH and 12 MEDIUM findings. No scan suppression, image promotion or exception.

Next: MG-111 coherent supported receiver remediation; MG-084 approved application
source/field/consumer and completion-audit contract; MG-075 reviewed provider
enablement and all retained feature, native/capacity/recovery/independent release
gates. External AI stays disabled. This checkpoint does not complete the app.
