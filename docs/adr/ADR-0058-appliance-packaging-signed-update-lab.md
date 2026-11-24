# ADR-0058 - Linux appliance packaging and signed update lab (HA/fleet, capture approval and failover proof gated)

- Status - Accepted for F12 local implementation ([checkpoint c021](../c021-appliance-signed-update-lab.md)). Local lab; HA/fleet gated.
- Date - 2026-11-25.
- Backlog - MG-101. Builds on [ADR-0054](ADR-0054-secrets-provider.md) (key references) and [ADR-0056](ADR-0056-offhost-backup-restore-drill.md) (pre-update backup).

## Context

MediGuard runs from a developer checkout. MG-101 asks for a packaged Linux appliance and an update path that cannot install something unsigned, older or altered. The product stays agentless; the appliance must not enable live capture or add any control action.

## Decision

1. **Bundle definition** in `infra/appliance/`: one pinned-by-digest application image definition (`Dockerfile.appliance`, used for api, worker and forwarder), the existing pinned Zeek image for an offline replay job, five systemd units (api, worker, forwarder, zeek-replay, target), an env file of references only, an `images.env` of digest-pinned images, and `install.sh`.
2. **No live capture.** `MEDIGUARD_CAPTURE_MODE` must be `fixture` or `pcap_replay`; the installer refuses anything else, the forwarder unit refuses `live`, and the Zeek job runs `--network=none` reading a read-only synthetic PCAP. No unit holds `NET_RAW`, `NET_ADMIN` or host networking. The installer starts and enables nothing.
3. **Signed manifest.** Ed25519 (`cryptography`) over canonical JSON of the payload: version, artifact file names with sha256 and size, digest-pinned image references, minimum previous version, migration head, release notes digest. The signing seed comes from an F8 reference (`MEDIGUARD_UPDATE_SIGNING_KEY_REF`); verification needs only a public key file. Signature is checked before any payload field is trusted.
4. **Verify** refuses: bad or malformed signature, key id mismatch (wrong key), downgrade, same version, a current version below the manifest's minimum previous version, an artifact or release-notes digest/size mismatch or missing file, unsafe artifact names, unpinned images, oversized manifests.
5. **Apply order:** verify, F10 backup (must succeed and return an id, or nothing changes), stage and re-verify the copied files, migrate only if the head changed, switch the state record, health check with bounded retries.
6. **Rollback:** on any failure after the backup the previous state record is restored and the staged release removed; if a migration ran, the pre-update backup is restored through an injected hook. `--rollback` does the same on operator request after a successful update, after re-verifying the retained previous release against its signed manifest.
7. **Release layout and state** under `MEDIGUARD_APPLIANCE_ROOT`: `state.json`, `journal.jsonl` (event codes, versions, backup id; no secrets), `releases/<version>/`.
8. **Output** is fixed codes and the label "local lab; HA/fleet gated". No key, token, URL or reference is printed, logged or stored in state or journal.

## Honest limits

- The lab default for the database restore hook runs the F10 restore drill against the named backup (a verified restore into a scratch database). It does not cut the live database over; in-place cutover stays an operator step per the [DR runbook](../dr-runbook-lab.md). The state and files are rolled back; the live database is only as restored as the operator makes it. This is stated in every output field `database=`.
- Updating a database in place after a migration cannot be undone by downgrading data without restoring the backup; data written after the backup is lost on a rollback that restores it.
- The signing key, the verifying key and the bundle are all held by one lab operator: no key ceremony, rotation, revocation list, transparency log or hardware custody. A rollback-protection counter beyond the current version is not implemented.
- The images are defined, not built or published; no registry, SBOM/scan gate for this image, or release acceptance is claimed (MG-107/111 stay open). The Zeek runtime acceptance remains per ADR-0020 and its review files.
- Not exercised on a real appliance or a systemd host. See the checkpoint for exactly what ran natively and in a Linux container.

## Gated (not built)

HA and fleet orchestration, customer capture approval and any live capture, capacity and failover proof, production PKI and key custody, a signed-image registry and supply-chain attestation, unattended or remote updates.

## Boundaries kept

Agentless, synthetic data, no payload, no device telemetry, no remote control, enforcement or clinical advice. An update changes MediGuard software only and says nothing about a medical device.
