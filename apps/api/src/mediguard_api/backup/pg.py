"""PostgreSQL access for the backup lab: guarded targets, docker-exec pg_dump/pg_restore, owned DBs.

Every target is a loopback database on a worktree lab port. The main checkout's ports (5432 and
55432) are refused. The dump and restore binaries run inside the container that publishes the
port, so no host PostgreSQL client is needed and the password never appears in an argument list
(it is passed by name through the environment). Failures carry fixed codes only.
"""

import os
import re
import shutil
import subprocess
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from mediguard_api.backup.crypto import BackupError

# The dev database (55440) and every main-checkout port are refused as source and target.
# 56441-56449 serve worktrees whose 55441 falls in a Windows reserved port range.
SOURCE_PORTS = (*range(55441, 55450), *range(56441, 56450))
DRILL_PORTS = SOURCE_PORTS
OWNED_NAME = re.compile(r"mgdrill_[a-f0-9]{32}")
SUBPROCESS_TIMEOUT = 600


def _loopback_url(raw: str, ports: Sequence[int], code: str) -> URL:
    try:
        url = make_url(raw)
    except Exception:
        raise BackupError(code) from None
    if (
        url.drivername != "postgresql+psycopg"
        or url.host not in {"127.0.0.1", "localhost"}
        or url.port not in ports
        or not url.database
        or not url.username
        or url.query
    ):
        raise BackupError(code)
    return url


def require_source(raw: str) -> URL:
    return _loopback_url(raw, SOURCE_PORTS, "backup_source_refused")


def require_drill_server(raw: str) -> URL:
    return _loopback_url(raw, DRILL_PORTS, "drill_server_refused")


def find_container(port: int) -> str:
    """The single PostgreSQL container publishing this loopback port."""
    docker = shutil.which("docker")
    if docker is None:
        raise BackupError("docker_unavailable")
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv, port is an int from a guarded URL
            [
                docker,
                "ps",
                "--filter",
                f"publish={int(port)}",
                "--format",
                "{{.Names}}\t{{.Image}}",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise BackupError("docker_unavailable") from None
    rows = [line.split("\t") for line in done.stdout.splitlines() if line.strip()]
    if (
        done.returncode
        or len(rows) != 1
        or len(rows[0]) != 2
        or not rows[0][1].startswith("postgres")
    ):
        raise BackupError("postgres_container_not_found")
    return rows[0][0]


def _exec(
    container: str, url: URL, args: list[str], *, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    docker = shutil.which("docker")
    if docker is None or url.password is None:
        raise BackupError("docker_unavailable")
    env = {**os.environ, "PGPASSWORD": url.password}
    command = [docker, "exec", *(["-i"] if stdin is not None else []), "-e", "PGPASSWORD"]
    try:
        return subprocess.run(  # noqa: S603 - fixed argv; container name comes from docker ps
            [*command, container, *args],
            input=stdin,
            capture_output=True,
            check=False,
            env=env,
            timeout=SUBPROCESS_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise BackupError("docker_unavailable") from None


def _connection_args(url: URL) -> list[str]:
    return ["-h", "127.0.0.1", "-p", "5432", "-U", str(url.username), "-d", str(url.database)]


# Derived, short-lived data that must never be backed up (ADR-0063): the minimized facts of
# queued AI assistance jobs. The table structure is dumped; its rows are not.
EXCLUDED_DATA_TABLES = ("ai_assistance_jobs",)


def dump_database(container: str, url: URL, snapshot_id: str) -> bytes:
    if not re.fullmatch(r"[0-9A-F]{8}-[0-9A-F]{8}-[0-9]", snapshot_id):
        raise BackupError("snapshot_invalid")
    done = _exec(
        container,
        url,
        [
            "pg_dump",
            "-Fc",
            f"--snapshot={snapshot_id}",
            *(f"--exclude-table-data={name}" for name in EXCLUDED_DATA_TABLES),
            *_connection_args(url),
        ],
    )
    if done.returncode or not done.stdout:
        raise BackupError("dump_failed")
    return done.stdout


def restore_database(container: str, url: URL, dump: bytes) -> None:
    done = _exec(
        container,
        url,
        [
            "pg_restore",
            "--single-transaction",
            "--exit-on-error",
            "--no-owner",
            "--no-privileges",
            *_connection_args(url),
        ],
        stdin=dump,
    )
    if done.returncode:
        raise BackupError("restore_failed")


def server_version(engine: Engine) -> str:
    with engine.connect() as connection:
        return str(connection.scalar(text("SHOW server_version")))


@contextmanager
def owned_database(server: URL) -> Iterator[URL]:
    """Create a uniquely named database from template0 and always drop exactly that one."""
    name = f"mgdrill_{uuid.uuid4().hex}"
    if not OWNED_NAME.fullmatch(name):
        raise BackupError("drill_database_name_invalid")
    admin = create_engine(
        server,
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )
    created = False
    try:
        try:
            with admin.connect() as connection:
                connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE template0'))
            created = True
        except SQLAlchemyError:
            raise BackupError("drill_database_create_failed") from None
        yield server.set(database=name)
    finally:
        try:
            if created:
                drop_owned(admin, name)
        finally:
            admin.dispose()


def database_exists(admin: Engine, name: str) -> bool:
    with admin.connect() as connection:
        return bool(
            connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name})
        )


def drop_owned(admin: Engine, name: str) -> None:
    """Drop only a database this module created (name pattern); lingering sessions are ours."""
    if not OWNED_NAME.fullmatch(name):
        raise BackupError("drill_database_name_invalid")
    try:
        with admin.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        if database_exists(admin, name):
            raise BackupError("drill_database_drop_failed")
    except SQLAlchemyError:
        raise BackupError("drill_database_drop_failed") from None
