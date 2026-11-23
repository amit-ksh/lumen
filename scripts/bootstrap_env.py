"""Create local-only secrets once; never overwrite or print their values."""

import argparse
import os
import secrets
from pathlib import Path


def _port(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default
    if not value.isdigit() or not 1024 <= int(value) <= 65535:
        raise SystemExit(f"error: {name} must be a port in 1024..65535")
    return int(value)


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
    # Optional per-worktree overrides; defaults are unchanged.
    db_port = _port("MEDIGUARD_DB_PORT", 5432)
    test_db_port = _port("MEDIGUARD_TEST_DB_PORT", 55432)
    api_port = _port("MEDIGUARD_API_PORT", 8000)
    web_port = _port("MEDIGUARD_WEB_PORT", 3000)
    project = os.environ.get("MEDIGUARD_COMPOSE_PROJECT", "")
    values = {
        "APP_ENV": "development",
        "DATABASE_URL": f"postgresql+psycopg://mediguard:{password}@127.0.0.1:{db_port}/mediguard_dev",
        "POSTGRES_USER": "mediguard",
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": "mediguard_dev",
        "SESSION_SECRET": secrets.token_hex(32),
        "SENSOR_TOKEN_PEPPER": secrets.token_hex(32),
        "SESSION_COOKIE_SECURE": "false",
        "WEB_ORIGIN": f"http://127.0.0.1:{web_port}",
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
                f"postgresql+psycopg://mediguard_test:{password}@127.0.0.1:{test_db_port}/mediguard_test"
            ),
        }
    if db_port != 5432 and not args.test:
        values["DB_HOST_PORT"] = str(db_port)
    if args.test and test_db_port != 55432:
        values["TEST_DB_HOST_PORT"] = str(test_db_port)
    if api_port != 8000 and not args.test:
        values["MEDIGUARD_API_PORT"] = str(api_port)
    if project:
        values["COMPOSE_PROJECT_NAME"] = project + ("-test" if args.test else "")
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
    print("environment: created ignored local settings with generated secrets")


if __name__ == "__main__":
    main()
