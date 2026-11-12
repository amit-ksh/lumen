"""Create local-only secrets once; never overwrite or print their values."""

import argparse
import os
import secrets
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Create local secrets once; preserve existing files"
    )
    parser.add_argument(
        "--test", action="store_true", help="create isolated PostgreSQL test settings"
    )
    args = parser.parse_args()
    target = root / (".env.test" if args.test else ".env")
    if target.exists():
        print("environment: existing settings preserved")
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
        "WEB_ORIGIN": "http://127.0.0.1:3000",
        "API_ALLOWED_HOSTS": '["127.0.0.1","localhost"]',
        "SESSION_TTL_SECONDS": "1800",
        "AI_ENABLED": "false",
        "GEMINI_API_KEY": "",
        "DEMO_MODE": "true",
        "DEMO_SEED": "false",
        "LOG_LEVEL": "INFO",
    }
    if args.test:
        values = {
            "POSTGRES_USER": "mediguard_test",
            "POSTGRES_PASSWORD": password,
            "POSTGRES_DB": "mediguard_test",
            "TEST_DATABASE_URL": (
                f"postgresql+psycopg://mediguard_test:{password}@127.0.0.1:55432/mediguard_test"
            ),
        }
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
    print("environment: created ignored local settings with generated secrets")


if __name__ == "__main__":
    main()
