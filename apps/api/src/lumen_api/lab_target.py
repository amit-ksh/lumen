"""Shared lab-target rules for the seed and operator commands.

The default lab database is on loopback. The containerised demo (infra/compose/demo.yaml) reaches
its database by the Compose service name `db` on the private Compose network, which is not
published on any host port. That host is accepted only when the image explicitly opts in through
LUMEN_LAB_CONTAINER=lumen-demo, and every other lab rule (development environment, demo mode, AI
off, database `lumen_dev`, role `lumen`, port 5432, no query string) still applies.
"""

import os
import subprocess
from pathlib import Path
from typing import Final

LOOPBACK_HOSTS: Final = frozenset({"127.0.0.1", "localhost"})
CONTAINER_MARKER_VARIABLE: Final = "LUMEN_LAB_CONTAINER"
CONTAINER_MARKER: Final = "lumen-demo"
CONTAINER_DB_HOST: Final = "db"
CONTAINER_DB_PORT: Final = 5432


def in_lab_container() -> bool:
    return os.environ.get(CONTAINER_MARKER_VARIABLE) == CONTAINER_MARKER


def is_lab_host(host: str | None, port: int | None) -> bool:
    """True for loopback, or for the compose service `db` on 5432 inside the lab container."""
    if host in LOOPBACK_HOSTS:
        return True
    return (
        host == CONTAINER_DB_HOST
        and (port or CONTAINER_DB_PORT) == CONTAINER_DB_PORT
        and in_lab_container()
    )


def is_private_delivery(root: Path, path: Path) -> bool:
    """The credential file must not be committable.

    In a repository checkout that means git ignores it. The demo image has no git binary and no
    `.git` directory, so nothing in it can be committed; the lab-container opt-in plus the absence
    of `.git` stands in for the ignore check.
    """
    if in_lab_container() and not (root / ".git").exists():
        return True
    try:
        result = subprocess.run(
            ["git", "check-ignore", "--quiet", "--", str(path)],
            cwd=root,
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0
