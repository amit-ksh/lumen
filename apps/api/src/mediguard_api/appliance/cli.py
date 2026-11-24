"""Operator commands for the signed update lab (ADR-0058). Local lab; HA/fleet gated.

`verify`, `apply`, `rollback`, `status` act on an appliance root; `sign` builds and signs a
manifest from a bundle directory (release tooling, key from an F8 reference). Output is fixed
codes only; keys, URLs and references are never printed.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from mediguard_api.appliance.manifest import (
    LABEL,
    UpdateRefused,
    build_payload,
    private_from_secret,
    public_from_line,
    sign_manifest,
)
from mediguard_api.appliance.updater import Appliance, Outcome, Ports
from mediguard_api.secretstore.sources import SecretError, SecretResolver

ROOT = Path(__file__).resolve().parents[5]
BACKUP_ID_RE = re.compile(r"\bbackup_id=([A-Za-z0-9_.-]{1,128})\b")
MAX_OUTPUT = 64 * 1024


def _run_mg(task: str, *extra: str, timeout: int = 900) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, str(ROOT / "scripts" / "mg.py"), task, *extra],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("command_failed")
    return completed.stdout[:MAX_OUTPUT]


def _backup() -> str:
    match = BACKUP_ID_RE.search(_run_mg("backup-offhost"))
    if not match:
        raise RuntimeError("backup_id_missing")
    return match.group(1)


def _migrate(head: str) -> None:
    subprocess.run(  # noqa: S603 - head is validated by the manifest schema
        [sys.executable, "-m", "alembic", "-c", "apps/api/alembic.ini", "upgrade", head],
        cwd=ROOT,
        capture_output=True,
        timeout=900,
        check=True,
    )


def _health() -> bool:
    raw = os.environ.get("MEDIGUARD_APPLIANCE_HEALTH_PORT", "8000")
    port = int(raw) if raw.isdigit() and 1024 <= int(raw) <= 65535 else 8000
    try:
        with urllib.request.urlopen(  # noqa: S310 - fixed loopback http URL
            f"http://127.0.0.1:{port}/health/ready", timeout=5
        ) as response:
            return bool(response.status == 200)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _restore_db(backup_id: str) -> str:
    """Lab: prove the pre-update backup restores (scratch database); cutover stays operator-owned.

    The DR runbook never replaces a live database automatically; in-place cutover is gated.
    """
    _run_mg("restore-drill", "--backup-id", backup_id)
    return "backup_restore_verified_scratch_cutover_is_operator_step"


def default_ports() -> Ports:
    return Ports(backup=_backup, migrate=_migrate, health=_health, restore_db=_restore_db)


def _public(args: argparse.Namespace):  # type: ignore[no-untyped-def]
    path = args.public_key_file or os.environ.get("MEDIGUARD_UPDATE_PUBLIC_KEY_FILE")
    if not path:
        raise UpdateRefused("public_key_required")
    try:
        return public_from_line(Path(path).read_text(encoding="utf-8"))
    except OSError:
        raise UpdateRefused("public_key_unreadable") from None


def _root(args: argparse.Namespace) -> Path:
    raw = args.appliance_root or os.environ.get("MEDIGUARD_APPLIANCE_ROOT")
    if not raw:
        raise UpdateRefused("appliance_root_required")
    return Path(raw)


def _print(outcome: Outcome) -> int:
    detail = " ".join(f"{k}={v}" for k, v in sorted(outcome.detail.items()))
    print(f"status={'ok' if outcome.ok else 'refused'} code={outcome.code} {detail}".rstrip())
    print(f"label={LABEL!r}")
    return 0 if outcome.ok else 1


def sign_command(args: argparse.Namespace) -> int:
    ref = os.environ.get("MEDIGUARD_UPDATE_SIGNING_KEY_REF")
    if not ref:
        raise UpdateRefused("signing_key_required")
    try:
        private = private_from_secret(SecretResolver().resolve(ref).get_secret_value())
    except SecretError:
        raise UpdateRefused("signing_key_unavailable") from None
    bundle = Path(args.bundle_dir)
    payload = build_payload(
        version=args.version,
        min_previous_version=args.min_previous,
        migration_head=args.migration_head,
        bundle_dir=bundle,
        artifact_files=args.artifact,
        release_notes_file=args.release_notes,
        images=args.image,
    )
    with Path(args.manifest).open("x", encoding="utf-8") as handle:
        json.dump(sign_manifest(payload, private), handle, sort_keys=True, indent=2)
    print(f"status=signed version={args.version} label={LABEL!r}")
    return 0


def main(argv: list[str] | None = None, ports: Ports | None = None) -> int:
    parser = argparse.ArgumentParser(prog="appliance-update")
    parser.add_argument("command", choices=("verify", "apply", "rollback", "status", "sign"))
    parser.add_argument("--appliance-root")
    parser.add_argument("--public-key-file")
    parser.add_argument("--manifest")
    parser.add_argument("--bundle-dir")
    parser.add_argument("--version")
    parser.add_argument("--min-previous")
    parser.add_argument("--migration-head")
    parser.add_argument("--release-notes")
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--image", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        if args.command == "sign":
            for name in ("manifest", "bundle_dir", "version", "min_previous", "migration_head"):
                if not getattr(args, name):
                    raise UpdateRefused("sign_arguments_required")
            if not args.release_notes or not args.artifact:
                raise UpdateRefused("sign_arguments_required")
            return sign_command(args)
        appliance = Appliance(_root(args), _public(args), ports or default_ports())
        if args.command == "status":
            state = appliance.status()
            print(f"status=ok current_version={state['current_version']} label={LABEL!r}")
            return 0
        if args.command == "rollback":
            return _print(appliance.rollback())
        if not args.manifest or not args.bundle_dir:
            raise UpdateRefused("manifest_and_bundle_required")
        if args.command == "verify":
            manifest = appliance.verify(Path(args.manifest), Path(args.bundle_dir))
            return _print(Outcome(True, "verified", {"version": manifest.version}))
        return _print(appliance.apply(Path(args.manifest), Path(args.bundle_dir)))
    except UpdateRefused as error:
        print(f"status=refused code={error.code} label={LABEL!r}")
        return 1
    except Exception:
        print("status=refused code=update_command_failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
