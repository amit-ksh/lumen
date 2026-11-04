"""Create local-only secrets once; never overwrite or print their values."""

import os
import secrets
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    target = root / ".env"
    if target.exists():
        print("environment: existing .env preserved")
        return
    password = secrets.token_hex(32)
    values = {
        "APP_ENV": "development",
        "DATABASE_URL": f"postgresql+psycopg://mediguard:{password}@127.0.0.1:5432/mediguard_dev",
        "POSTGRES_USER": "mediguard",
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": "mediguard_dev",
        "SESSION_SECRET": secrets.token_hex(32),
        "SENSOR_TOKEN_PEPPER": secrets.token_hex(32),
        "SESSION_COOKIE_SECURE": "false",
        "AI_ENABLED": "false",
        "DEMO_MODE": "true",
        "DEMO_SEED": "false",
        "LOG_LEVEL": "INFO",
    }
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
    print("environment: created ignored local .env with generated secrets")


if __name__ == "__main__":
    main()
