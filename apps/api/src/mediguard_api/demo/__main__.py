import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import database_engine, transaction
from mediguard_api.demo.private_files import _no_link
from mediguard_api.demo.service import SeedError, seed_with_delivery
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.settings import Settings

# 5432 is the default developer database; 55440-55449 are isolated per-worktree databases,
# and 56440-56449 serve worktrees whose 5544x port falls in a Windows reserved range.
# The routing digest below stays port-independent so bundles remain portable.
DEVELOPER_PORTS = frozenset({5432, *range(55440, 55450), *range(56440, 56450)})


def validate_target(settings: Settings) -> str:
    if (
        settings.app_env != "development"
        or not settings.demo_mode
        or settings.ai_enabled
        or settings.database_url is None
        or settings.sensor_token_pepper is None
        or settings.session_secret is None
    ):
        raise SeedError("local_demo_required")
    target = make_url(settings.database_url.get_secret_value())
    if (
        target.drivername != "postgresql+psycopg"
        or target.host not in {"127.0.0.1", "localhost"}
        or (target.port or 5432) not in DEVELOPER_PORTS
        or target.database != "mediguard_dev"
        or target.username != "mediguard"
        or target.query
    ):
        raise SeedError("developer_database_required")
    routing = {
        "driver": target.drivername,
        "host": "loopback",
        "port": 5432,
        "database": target.database,
        "schema": "public",
        "user": target.username,
    }
    return hashlib.sha256(
        json.dumps(routing, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def delivery_path(root: Path) -> Path:
    if not (root / "AGENTS.md").is_file() or not (root / "uv.lock").is_file():
        raise SeedError("repository_root_required")
    parent = root / "data" / "generated"
    path = parent / "local-demo" / "credentials.json"
    for candidate in [root / "data", parent, parent / "local-demo", path]:
        if candidate.exists():
            _no_link(candidate)
        if candidate.is_symlink() or not candidate.resolve().is_relative_to(root):
            raise SeedError("unsafe_delivery_path")
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", str(path)],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if ignored.returncode != 0:
        raise SeedError("ignored_delivery_required")
    parent.mkdir(exist_ok=True)
    return path


def main() -> int:
    engine = None
    try:
        settings = Settings()
        target_key = validate_target(settings)
        path = delivery_path(Path.cwd().resolve())
        assert settings.database_url is not None and settings.sensor_token_pepper is not None
        engine = database_engine(settings.database_url.get_secret_value())
        proofs = SensorProofs(settings.sensor_token_pepper.get_secret_value())
        with transaction(engine) as session:
            # Confirm actual server target as well as the DSN gate; print neither value.
            from sqlalchemy import text

            actual = session.execute(
                text("SELECT current_user, current_database(), current_schema()")
            ).one()
            if tuple(actual) != ("mediguard", "mediguard_dev", "public"):
                raise SeedError("developer_database_required")
            result = seed_with_delivery(
                session, path, proofs, Passwords(), target_key, datetime.now(UTC)
            )
        print("seed_status:", result)
        print("credentials_file:", path)
        print("synthetic_only: true; no heartbeat/event/alert created")
        return 0
    except Exception:
        # Never echo DSNs, bundle contents, validation input or raw exception text.
        print("error: demo_seed_failed")
        print(
            'help: "Check the local-only gates and private bundle procedure '
            'in docs/36-demo-seed.md."'
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
