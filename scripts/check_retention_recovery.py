"""Read-only comparison of two offline loopback recovery databases."""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from mediguard_api.db import database_engine
from mediguard_api.retention.recovery import (
    capture_record,
    check_coverage,
    check_record,
    snapshot,
)
from mediguard_api.retention.recovery_record import RECORD_BYTE_LIMIT, RecoveryBlocked, read_record
from mediguard_runtime.private_files import PrivateFileError, read_private, write_private_once
from sqlalchemy.engine import URL, make_url


def _url(name: str) -> URL:
    raw = os.environ.get(name)
    if not raw:
        raise RecoveryBlocked("recovery_configuration_required")
    url = make_url(raw)
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in {"127.0.0.1", "localhost"}
        or not url.database
        or not url.username
        or url.query
    ):
        raise RecoveryBlocked("local_recovery_database_required")
    return url


def _record_path() -> Path:
    value = os.environ.get("MEDIGUARD_RECOVERY_RECORD_PATH")
    if not value:
        raise RecoveryBlocked("recovery_record_path_required")
    path = Path(value)
    if not path.is_absolute() or path.parent.resolve() != path.parent:
        raise RecoveryBlocked("private_recovery_path_required")
    root = Path(__file__).resolve().parents[1]
    if path.is_relative_to(root):
        ignored = subprocess.run(
            ["git", "check-ignore", "--quiet", "--", str(path)],
            cwd=root,
            capture_output=True,
            check=False,
            timeout=5,
        )
        if ignored.returncode != 0:
            raise RecoveryBlocked("private_recovery_path_required")
    return path


def _run(args: Sequence[str], cleanup: ExitStack) -> dict[str, object]:
    mode = tuple(args)
    if mode == ("capture-record",):
        path = _record_path()
        reference = _url("MEDIGUARD_RECOVERY_REFERENCE_URL")
        engine = database_engine(reference.render_as_string(hide_password=False))
        cleanup.callback(engine.dispose)
        with snapshot(engine) as source:
            data = capture_record(source).canonical_bytes()
        write_private_once(path, data, max_bytes=RECORD_BYTE_LIMIT)
        return {"status": "record_captured", "sha256": sha256(data).hexdigest()}

    if mode == ("check-record",):
        digest = os.environ.get("MEDIGUARD_RECOVERY_RECORD_SHA256")
        if not digest:
            raise RecoveryBlocked("trusted_recovery_digest_required")
        data = read_private(_record_path(), max_bytes=RECORD_BYTE_LIMIT)
        record = read_record(data, digest)
        candidate = _url("MEDIGUARD_RECOVERY_CANDIDATE_URL")
        engine = database_engine(candidate.render_as_string(hide_password=False))
        cleanup.callback(engine.dispose)
        with snapshot(engine) as restored:
            result = check_record(record, restored)
        return {"status": "fences_verified", **asdict(result)}

    if mode:
        raise RecoveryBlocked("invalid_recovery_arguments")
    reference = _url("MEDIGUARD_RECOVERY_REFERENCE_URL")
    candidate = _url("MEDIGUARD_RECOVERY_CANDIDATE_URL")
    if (reference.port or 5432, reference.database) == (candidate.port or 5432, candidate.database):
        raise RecoveryBlocked("distinct_recovery_databases_required")
    reference_engine = database_engine(reference.render_as_string(hide_password=False))
    cleanup.callback(reference_engine.dispose)
    candidate_engine = database_engine(candidate.render_as_string(hide_password=False))
    cleanup.callback(candidate_engine.dispose)
    with snapshot(reference_engine) as source, snapshot(candidate_engine) as restored:
        result = check_coverage(source, restored)
    return {"status": "fences_verified", **asdict(result)}


def main(args: Sequence[str] = ()) -> int:
    try:
        with ExitStack() as cleanup:
            outcome = _run(args, cleanup)
    except RecoveryBlocked as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        return 1
    except (PrivateFileError, OSError):
        print(json.dumps({"status": "blocked", "reason": "private_recovery_record_unavailable"}))
        return 1
    except Exception:
        print(json.dumps({"status": "blocked", "reason": "recovery_check_failed"}))
        return 1
    print(json.dumps(outcome))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
