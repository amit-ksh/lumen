"""Read-only comparison of two offline loopback recovery databases."""

import json
import os
from contextlib import ExitStack
from dataclasses import asdict

from mediguard_api.db import database_engine
from mediguard_api.retention.recovery import RecoveryBlocked, check_coverage, snapshot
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


def main() -> int:
    try:
        reference = _url("MEDIGUARD_RECOVERY_REFERENCE_URL")
        candidate = _url("MEDIGUARD_RECOVERY_CANDIDATE_URL")
        if (reference.port or 5432, reference.database) == (
            candidate.port or 5432,
            candidate.database,
        ):
            raise RecoveryBlocked("distinct_recovery_databases_required")
        with ExitStack() as cleanup:
            reference_engine = database_engine(reference.render_as_string(hide_password=False))
            cleanup.callback(reference_engine.dispose)
            candidate_engine = database_engine(candidate.render_as_string(hide_password=False))
            cleanup.callback(candidate_engine.dispose)
            with snapshot(reference_engine) as source, snapshot(candidate_engine) as restored:
                result = check_coverage(source, restored)
    except RecoveryBlocked as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}))
        return 1
    except Exception:
        print(json.dumps({"status": "blocked", "reason": "recovery_check_failed"}))
        return 1
    print(json.dumps({"status": "fences_verified", **asdict(result)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
