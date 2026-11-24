# c021 - Linux appliance packaging and signed update lab (F12; MG-101; ADR-0058)

**Local lab; HA/fleet gated.** Customer capture approval, live capture, capacity and failover proof, fleet orchestration, production PKI/key custody and a signed-image registry stay gated. See [ADR-0058](adr/ADR-0058-appliance-packaging-signed-update-lab.md), the [operator doc](appliance-install-update-rollback-lab.md), [c020](c020-offhost-backup-dr-lab.md) and [ADR-0054](adr/ADR-0054-secrets-provider.md).

## Built

- `infra/appliance/`: `Dockerfile.appliance` (digest-pinned bases, non-root, `pcap_replay` default), systemd units for api, worker, forwarder, Zeek offline replay and a target (hardened, `podman run` with read-only root, all capabilities dropped, no host network), `mediguard.env.example` (references only), `images.env.example` (digest pins), `install.sh` (refuses non-root, live capture, secret values, undigested images; starts nothing), `container-lint.sh`.
- `mediguard_api.appliance` (`manifest`, `updater`, `cli`) and `scripts/mg.py appliance-update --verify|--apply|--rollback`. No migration, API or UI change.

## What ran, and where

Native (Windows 11, project venv, Python 3.13): `tests/test_appliance_update.py` and `tests/test_appliance_packaging.py`: 30 passed, 1 skipped (shellcheck absent on Windows). ruff format/check and `mypy` on `mediguard_api/appliance` clean. `tests/test_local_tasks.py` has the one pre-existing failure (`test_web_task_passes_the_configured_port_without_selecting_another`), unrelated.

In Linux containers (Docker Desktop, WSL2 kernel 6.18, throwaway `--rm` containers, removed afterwards):
- `debian:trixie-slim` with systemd 257 and shellcheck 0.10.0 via `infra/appliance/container-lint.sh`: `systemd-analyze verify` on all four services and the target passed; `shellcheck -s sh install.sh` passed (after one SC1007 fix); the installer staged with `DESTDIR` produced the expected files, and refused live capture mode, a tag image and a secret value in the env file.
- The pinned `python:3.13.18-slim-trixie`: the same two test files, 30 passed, 1 skipped (a native-only skip), run against the real Linux kernel's filesystem and `os.replace`.

Simulated, not real: the F10 backup, migration, health and database-restore effects are injected fakes in the tests (the order and arguments are asserted). The real defaults (`mg backup-offhost`, `alembic upgrade`, an HTTP check on loopback, `restore-drill`) were not run end to end for an update in this checkpoint. The OCI image was not built, no image was pulled or published, no unit was started under systemd (only `verify`, which does not execute them), and `podman` was a stub. Nothing was installed on a real appliance.

## Tests (all named behaviors)

Bad signature and a modified payload refused; wrong key refused; downgrade and same version refused; minimum previous version enforced; tampered artifact, tampered release notes and a missing artifact refused with no side effects; unpinned image and a signed traversal file name refused; backup taken before any change (and a backup failure aborts untouched); health failure rolls back state, removes the staged release and restores the database from the backup id; migration failure rolls back; no database restore when no migration ran; a failed restore is reported; operator rollback and re-apply; rollback refused when the retained previous release was tampered; not-installed and oversized or malformed manifests; secrets (the signing seed) absent from output, logs, state and journal. Packaging checks: unit hardening keys, unprivileged and no `--privileged`/host network/`NET_RAW`, loopback-only publish, offline Zeek replay with `--network=none`, capture-mode guards, references-only env, digest pins, installer guards.

## Risks and follow-ups

Single-operator keys (no ceremony, rotation or revocation), no rollback counter beyond the current version, in-place database cutover is manual, the image is unbuilt and unscanned (MG-107/111), systemd start-up on a real host unverified, `systemd-analyze security` exposure scoring not run. Gated: HA and fleet, capture approval, failover proof. Register: R-045.
