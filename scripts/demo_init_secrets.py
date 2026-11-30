"""Create the lab-only secrets of the containerised demo once; never overwrite or print them.

Runs as the first job of infra/compose/demo.yaml and writes into the named volume mounted at
/run/lumen-secrets. The values are random per volume and never part of an image or the repository.
"""

import os
import secrets
import sys
from pathlib import Path

TARGET = Path(os.environ.get("LUMEN_DEMO_SECRETS_DIR", "/run/lumen-secrets"))


def write_once(path: Path, content: str) -> bool:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
    return True


def main() -> int:
    if not TARGET.is_dir():
        print("error: secrets_volume_missing")
        return 1
    password = secrets.token_hex(32)
    created = write_once(TARGET / "pg_password", password)
    if created:
        env = {
            "APP_ENV": "development",
            "DATABASE_URL": f"postgresql+psycopg://lumen:{password}@db:5432/lumen_dev",
            "SESSION_SECRET": secrets.token_hex(32),
            "SENSOR_TOKEN_PEPPER": secrets.token_hex(32),
        }
        if not write_once(TARGET / "lab.env", "".join(f"{k}={v}\n" for k, v in env.items())):
            print("error: secrets_half_written; run `docker compose down -v` to reset")
            return 1
    elif not (TARGET / "lab.env").is_file():
        print("error: secrets_half_written; run `docker compose down -v` to reset")
        return 1
    print("lab secrets:", "created" if created else "already present (kept)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
