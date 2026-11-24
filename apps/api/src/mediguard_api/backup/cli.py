"""Operator commands: `backup-offhost` and `restore-drill` (F10; ADR-0056). Local lab only.

Secrets come from F8 references (env or file) and are never printed. Output carries fixed codes,
counts and timings. All timings are "local lab only; not an agreed RPO/RTO".
"""

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

from mediguard_api.anchoring.cli import build_signer
from mediguard_api.anchoring.cli import build_store as build_anchor_store
from mediguard_api.anchoring.service import parse_public_keys, public_key_line
from mediguard_api.anchoring.store import StoreError
from mediguard_api.backup.crypto import BackupError
from mediguard_api.backup.service import LABEL, create_backup, percentile, run_drill
from mediguard_api.backup.store import BackupStore
from mediguard_api.secretstore.sources import SecretError, SecretResolver
from mediguard_api.settings import Settings
from mediguard_api.tenancy.operator import OperatorError

ROOT = Path(__file__).resolve().parents[5]
MAX_RUNS = 25
DEFAULT_BUCKET = "mediguard-offhost-backups"


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    for file in (ROOT / ".env",):
        try:
            for line in file.read_text(encoding="utf-8").splitlines():
                key, separator, raw = line.partition("=")
                if separator and key.strip() == name and raw.strip():
                    return raw.strip()
        except OSError:
            continue
    return default


def _resolve(ref_name: str, default_ref: str | None = None) -> str:
    ref = _env(ref_name, default_ref)
    if not ref:
        raise BackupError("backup_configuration_required")
    try:
        return SecretResolver().resolve(ref).get_secret_value()
    except SecretError:
        raise BackupError("backup_secret_unavailable") from None


def _test_database_url() -> str:
    ref = _env("MEDIGUARD_DRILL_DATABASE_URL_REF")
    if ref:
        return SecretResolver().resolve(ref).get_secret_value()
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        try:
            for line in (ROOT / ".env.test").read_text(encoding="utf-8").splitlines():
                key, separator, raw = line.partition("=")
                if separator and key.strip() == "TEST_DATABASE_URL":
                    value = raw.strip()
        except OSError:
            pass
    if not value:
        raise BackupError("backup_configuration_required")
    return value


def build_backup_store(*, init_bucket: bool = False, retention_days: int = 1) -> BackupStore:
    endpoint = _env("MEDIGUARD_BACKUP_ENDPOINT")
    if not endpoint:
        raise BackupError("backup_configuration_required")
    bucket = _env("MEDIGUARD_BACKUP_BUCKET", DEFAULT_BUCKET) or DEFAULT_BUCKET
    try:
        store = BackupStore(
            endpoint,
            bucket,
            _resolve("MEDIGUARD_BACKUP_ACCESS_KEY_REF"),
            _resolve("MEDIGUARD_BACKUP_SECRET_KEY_REF"),
        )
        if init_bucket:
            store.ensure_bucket(retention_days)
        store.check_posture()
    except StoreError as error:
        message = str(error)
        raise BackupError(
            message if message.startswith("backup_bucket") else "backup_store_unavailable"
        ) from None
    return store


def _retention_days() -> int:
    raw = _env("MEDIGUARD_BACKUP_RETENTION_DAYS", "1") or "1"
    return int(raw) if raw.isdigit() and 1 <= int(raw) <= 3650 else 1


def backup_command(args: argparse.Namespace) -> int:
    settings = Settings()
    if settings.database_url is None:
        raise BackupError("backup_configuration_required")
    secret = _resolve("MEDIGUARD_BACKUP_KEY_REF")
    store = build_backup_store(init_bucket=args.init_bucket, retention_days=_retention_days())
    outcome = create_backup(
        settings.database_url.get_secret_value(), store, secret, retention_days=_retention_days()
    )
    print(
        f"status=backed_up backup_id={outcome.backup_id} archive_bytes={outcome.archive_bytes} "
        f"tables={outcome.table_count} rows={outcome.row_total} seconds={outcome.seconds:.2f} "
        f"label={LABEL!r}"
    )
    return 0


def _anchor_inputs(settings: Settings) -> tuple[Any, Any]:
    if not settings.audit_anchor_endpoint:
        return None, None
    if settings.audit_anchor_bucket == (_env("MEDIGUARD_BACKUP_BUCKET", DEFAULT_BUCKET)):
        raise BackupError("backup_bucket_must_differ_from_anchor_bucket")
    try:
        store = build_anchor_store(settings)
        keys = parse_public_keys(public_key_line(build_signer(settings).public))
    except (OperatorError, StoreError):
        raise BackupError("anchor_store_not_configured") from None
    return store, keys


def drill_command(args: argparse.Namespace) -> int:
    if not 1 <= args.runs <= MAX_RUNS:
        raise BackupError("runs_out_of_range")
    settings = Settings()
    secret = _resolve("MEDIGUARD_BACKUP_KEY_REF")
    store = build_backup_store()
    anchor_store, keys = _anchor_inputs(settings)
    server = _test_database_url()
    outcomes = []
    for number in range(1, args.runs + 1):
        result = run_drill(
            server,
            store,
            secret,
            backup_id=args.backup_id,
            anchor_store=anchor_store,
            anchor_keys=keys,
        )
        outcomes.append(result)
        print(
            f"run={number} ok={str(result.ok).lower()} backup_id={result.backup_id} "
            f"rpo_seconds={result.rpo_seconds} rto_seconds={result.rto_seconds} "
            f"tables={result.table_count} rows={result.row_total} anchor={result.anchor_status} "
            f"cleanup={result.cleanup} failure={result.failure or 'none'} "
            f"findings={','.join(result.findings) or 'none'}"
        )
    rto = [r.rto_seconds for r in outcomes if r.ok and r.rto_seconds is not None]
    rpo = [r.rpo_seconds for r in outcomes if r.ok and r.rpo_seconds is not None]
    summary = {
        "label": LABEL,
        "runs": len(outcomes),
        "passed": len(rto),
        "rto_seconds": {"p50": percentile(rto, 0.5), "p95": percentile(rto, 0.95)},
        "rpo_seconds": {"p50": percentile(rpo, 0.5), "p95": percentile(rpo, 0.95)},
        "rows": outcomes[-1].row_total,
        "tables": outcomes[-1].table_count,
        "archive_bytes": outcomes[-1].archive_bytes,
        "platform": platform.platform(),
        "processor_count": os.cpu_count(),
        "phases_last_run": outcomes[-1].phases,
        "warnings": sorted({w for r in outcomes for w in r.warnings}),
    }
    print("summary " + json.dumps(summary, sort_keys=True))
    if args.report_file:
        path = Path(args.report_file)
        if not path.parent.is_dir():
            raise BackupError("report_path_invalid")
        with path.open("x", encoding="utf-8") as handle:
            json.dump(summary, handle, sort_keys=True, indent=2)
    return 0 if len(rto) == len(outcomes) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="backup-offhost")
    parser.add_argument("command", choices=("backup", "drill"))
    parser.add_argument("--init-bucket", action="store_true")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--backup-id")
    parser.add_argument("--report-file")
    args = parser.parse_args(argv)
    try:
        return backup_command(args) if args.command == "backup" else drill_command(args)
    except BackupError as error:
        print(f"error: {error.code}")
        return 1
    except Exception:
        print("error: backup_command_failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
