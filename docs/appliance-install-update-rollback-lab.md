# Appliance install, update and rollback, local lab (F12; ADR-0058)

**Local lab; HA/fleet gated.** Agentless; capture is `fixture` or `pcap_replay` only; no live capture; synthetic data only. Nothing here concerns a medical device or advises action on one.

## Install

1. Build or obtain the digest-pinned images ([Dockerfile.appliance](../infra/appliance/Dockerfile.appliance), the Zeek image of ADR-0020). Put their `name@sha256:<64 hex>` references in `/etc/mediguard/images.env`; tags are refused.
2. Copy `infra/appliance/` to the host and review `mediguard.env.example`. It holds references only (`env:NAME` or `file:/abs/path`, ADR-0054). Create the secret files under `/etc/mediguard/secrets` (mode 0600) yourself; the installer never creates or prints secrets. Put the update public key (base64 raw Ed25519, one line) in `/etc/mediguard/update-public-key.txt`.
3. Run `sudo sh infra/appliance/install.sh`. It refuses non-root, any capture mode but `fixture` or `pcap_replay`, secret values in the env file, undigested or placeholder images. It installs unit files and directories, creates a `mediguard` system user, and runs `daemon-reload`. It starts and enables nothing.
4. Record the installed release (`Appliance.init_state`, or write `state.json` with `current_version` and `migration_head`), configure the F10 backup variables, then enable `mediguard.target` by hand when ready. `zeek-replay` runs only when `/var/lib/mediguard/replay/input.pcap` (a synthetic PCAP) exists.

## Sign (release tooling, key from an F8 reference)

`MEDIGUARD_UPDATE_SIGNING_KEY_REF=file:/path python -m mediguard_api.appliance.cli sign --manifest m.json --bundle-dir B --version 1.2.0 --min-previous 1.0.0 --migration-head <head> --artifact api.oci.tar --artifact units.tar --release-notes RELEASE_NOTES.txt --image name@sha256:...`

## Update

- `python scripts/mg.py appliance-update --verify --manifest m.json --bundle-dir B` checks signature, key, monotonic version, minimum previous version and every digest. Nothing changes.
- `python scripts/mg.py appliance-update --apply --manifest m.json --bundle-dir B` re-verifies, takes an F10 backup (aborts untouched if it fails), stages and re-verifies the copies, migrates if the head changed, switches the state and health-checks `http://127.0.0.1:<port>/health/ready`.
- A failed health check (or migration) restores the previous state record, removes the staged release and, if a migration ran, runs the restore hook for the pre-update backup. The exit code is 1 and the code printed names the reason.

## Roll back

`python scripts/mg.py appliance-update --rollback` after a successful update that must be undone. It re-verifies the retained previous release against its signed manifest, restores the pre-update backup if the update migrated the database, and returns the state to the previous version. Data written after the backup is lost when the database is restored. The same update can be applied again later.

**Database cutover is an operator step.** The lab restore hook verifies that the pre-update backup restores (F10 drill into a scratch database) and reports `database=backup_restore_verified_scratch_cutover_is_operator_step`. Replace the live database following the [DR runbook](dr-runbook-lab.md), then review access, invalidate sessions and rotate credentials.

## Refusal codes

`signature_invalid`, `signing_key_mismatch`, `manifest_malformed`, `manifest_too_large`, `downgrade_refused`, `version_not_newer`, `previous_version_too_old`, `artifact_digest_mismatch`, `artifact_missing`, `release_notes_digest_mismatch`, `artifact_name_invalid`, `image_not_pinned_by_digest`, `backup_failed`, `health_check_failed`, `health_check_failed_and_db_restore_failed`, `release_already_staged`, `nothing_to_roll_back`, `appliance_not_installed`.
