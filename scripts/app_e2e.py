"""Own the disposable PostgreSQL schema/API lifecycle for real application browser tests."""

import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import uvicorn
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from mediguard_api.auth.models import Role
from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import TENANT_SLUG, decode_bundle
from mediguard_api.demo.private_files import read_private, write_private_once
from mediguard_api.demo.service import seed_with_delivery
from mediguard_api.factory import create_app
from mediguard_api.sensors.mtls import SensorMtls
from mediguard_api.sensors.pki import IssuingCa
from mediguard_api.sensors.proofs import SensorProofs
from pydantic import SecretStr
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.schema import CreateSchema, DropSchema

from scripts.app_scenarios import prepare as prepare_scenarios
from scripts.app_scenarios import (
    prepare_configuration_retention,
    prepare_identity_approval,
    prepare_positive_expiry,
    prepare_retention,
)
from scripts.export_openapi import SchemaSettings
from scripts.lab_ca import create as create_lab_pki

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_HEADER = re.compile(
    r"^([ \t-]*(?:authorization|cookie|set-cookie|x-csrf-token):)[^\r\n]*",
    re.IGNORECASE,
)


RUNTIME_ENVIRONMENT = (
    "PATH",
    "SystemRoot",
    "WINDIR",
    "ComSpec",
    "TEMP",
    "TMP",
    "APPDATA",
    "LOCALAPPDATA",
    "USERPROFILE",
    "ALLUSERSPROFILE",
    "ProgramData",
    "ProgramFiles",
    "ProgramFiles(x86)",
    "ProgramW6432",
    "VOLTA_HOME",
    "PNPM_HOME",
    "PLAYWRIGHT_BROWSERS_PATH",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "PROCESSOR_ARCHITEW6432",
    "OS",
    "CI",
    "LANG",
    "LC_ALL",
    "NO_COLOR",
    "FORCE_COLOR",
)


def browser_environment() -> dict[str, str]:
    """Read named runtime paths/options only; never enumerate unrelated credentials."""
    return {
        **{
            name: value
            for name in RUNTIME_ENVIRONMENT
            if (value := os.environ.get(name)) is not None
        },
        "NEXT_TELEMETRY_DISABLED": "1",
        "AI_ENABLED": "false",
    }


def redact_browser_line(line: str) -> str:
    return PRIVATE_HEADER.sub(r"\1 [redacted]", line)


CREDENTIAL_IN_URL = re.compile(r"(://)[^/\s@]*@")


def describe_setup_error(error: BaseException) -> str:
    """Return a bounded, credential-free description of the setup failure."""
    chain: list[str] = []
    current: BaseException | None = error
    while current is not None and len(chain) < 4:
        text = CREDENTIAL_IN_URL.sub("://[redacted]@", str(current))[:400]
        chain.append(f"{type(current).__name__}: {text}")
        current = current.__cause__ or current.__context__
    frame = error.__traceback__
    where = ""
    while frame is not None and frame.tb_next is not None:
        frame = frame.tb_next
    if frame is not None:
        where = f" at {Path(frame.tb_frame.f_code.co_filename).name}:{frame.tb_lineno}"
    return "app_e2e detail: " + " <- ".join(chain) + where


def run() -> int:
    retention = "--retention-scenarios" in sys.argv[1:]
    volume = "--volume-scenarios" in sys.argv[1:]
    positive_expiry = "--positive-expiry-scenarios" in sys.argv[1:]
    configuration_retention = "--configuration-retention-scenarios" in sys.argv[1:]
    identity_approval = "--identity-approval-scenarios" in sys.argv[1:]
    audit_epoch = "--audit-epoch-scenarios" in sys.argv[1:]
    retention_scenarios = (retention, positive_expiry, configuration_retention, identity_approval)
    if sum(retention_scenarios) > 1:
        raise ValueError("select_one_retention_scenario")
    scenario_flags = {
        "--retention-scenarios",
        "--volume-scenarios",
        "--positive-expiry-scenarios",
        "--configuration-retention-scenarios",
        "--identity-approval-scenarios",
        "--audit-epoch-scenarios",
    }
    browser_args = [arg for arg in sys.argv[1:] if arg not in scenario_flags]
    raw = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env.test").get(
        "TEST_DATABASE_URL"
    )
    if not raw:
        raise ValueError("test_database_required")
    url = make_url(raw)
    if (
        url.drivername != "postgresql+psycopg"
        or url.database != "mediguard_test"
        or url.username != "mediguard_test"
        or url.host not in {"127.0.0.1", "localhost"}
        or url.query
    ):
        raise ValueError("isolated_test_database_required")
    schema = "mg_app_e2e_" + uuid4().hex
    assert re.fullmatch(r"mg_app_e2e_[a-f0-9]{32}", schema)
    private = ROOT / "artifacts" / ("app-e2e-" + uuid4().hex)
    credentials, delivery = private / "accounts.json", private / "bundle.json"
    admin = create_engine(
        url, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    engine = create_engine(
        url, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    created = False
    server = None
    worker = None
    listener = None

    @event.listens_for(engine, "connect")
    def scope_connection(dbapi, record):  # type: ignore[no-untyped-def]
        with dbapi.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (schema,))
            cursor.execute("SELECT set_config('lock_timeout', '5s', false)")
        dbapi.commit()

    try:
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        created = True
        with engine.begin() as connection:
            connection.dialect.default_schema_name = schema
            config = Config(str(ROOT / "apps/api/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        settings = SchemaSettings(
            app_env="test",
            database_url=None,
            session_secret=SecretStr(secrets.token_hex(32)),
            sensor_token_pepper=SecretStr(secrets.token_hex(32)),
            mfa_key=SecretStr(secrets.token_hex(32)),
            session_cookie_secure=False,
            ai_enabled=False,
            web_origin="http://127.0.0.1:3100",
            api_allowed_hosts=["127.0.0.1", "localhost"],
        )
        assert settings.sensor_token_pepper is not None
        lab_time = datetime.now(UTC) - timedelta(days=3 if any(retention_scenarios) else 0)
        with transaction(engine) as session:
            seed_with_delivery(
                session,
                delivery,
                SensorProofs(settings.sensor_token_pepper.get_secret_value()),
                Passwords(),
                secrets.token_hex(32),
                lab_time - timedelta(seconds=181),
            )
        bundle = decode_bundle(read_private(delivery))
        app = create_app(settings, engine=engine)
        # Throwaway lab issuing CA so the certificate screens can be exercised (ADR-0053).
        lab_pki = private / "lab-pki"
        create_lab_pki(lab_pki, datetime.now(UTC))
        app.state.sensor_mtls = SensorMtls(
            mode="off",
            ca=IssuingCa(
                (lab_pki / "issuing-chain.pem").read_bytes(),
                (lab_pki / "issuing-ca.key").read_bytes(),
            ),
        )
        clock = app.state.auth.clock
        if any(retention_scenarios):
            app.state.auth.clock = lambda: lab_time
        try:
            scenario = prepare_scenarios(
                app,
                engine,
                bundle,
                retention=retention,
                volume=volume,
                identity_approval=identity_approval,
            )
            if positive_expiry:
                prepare_positive_expiry(app, engine, bundle, lab_time)
            if configuration_retention:
                prepare_configuration_retention(app, engine, bundle)
        finally:
            app.state.auth.clock = clock
        retention_cases = (
            prepare_retention(app, engine, bundle, scenario, lab_time) if retention else {}
        )

        identity_approval_cases = (
            prepare_identity_approval(app, engine, bundle, scenario, lab_time)
            if identity_approval
            else {}
        )
        if audit_epoch:
            # Review persisted synthetic audit history at a later server time.
            app.state.auth.clock = lambda: clock() + timedelta(days=3)
        write_private_once(
            credentials,
            json.dumps(
                {
                    "workspace": TENANT_SLUG,
                    "retention_cases": retention_cases,
                    "identity_approval_cases": identity_approval_cases,
                    "audit_epoch_scenarios": audit_epoch,
                    "positive_expiry_scenarios": positive_expiry,
                    "positive_expiry_project": next(
                        (
                            arg.split("=", 1)[1]
                            for arg in browser_args
                            if arg.startswith("--project=")
                        ),
                        "desktop",
                    ),
                    "configuration_retention_scenarios": configuration_retention,
                    "volume_scenarios": volume,
                    "passwords": {
                        role.value: bundle.passwords[role].get_secret_value() for role in Role
                    },
                    "authorities": {
                        project: {
                            "username": authority.username,
                            "password": authority.password.get_secret_value(),
                        }
                        for project, authority in scenario.authorities.items()
                    },
                }
            ).encode(),
        )
        print(
            f"app_e2e: reviewed synthetic scenarios; {scenario.events} admitted, "
            f"{scenario.replayed} duplicates, {scenario.completed_sources} completed sources, "
            f"{scenario.worker_actions} fenced worker actions",
            flush=True,
        )
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=port,
                log_level="warning",
                access_log=False,
                proxy_headers=False,
            )
        )
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        deadline = time.monotonic() + 30
        while not server.started:
            if not worker.is_alive() or time.monotonic() >= deadline:
                raise RuntimeError("test_api_start_failed")
            time.sleep(0.05)
        env = {
            **browser_environment(),
            "MEDIGUARD_E2E": "true",
            "MEDIGUARD_E2E_API_PORT": str(port),
            "MEDIGUARD_E2E_CREDENTIALS": str(credentials),
        }
        executable = shutil.which("pnpm")
        if executable is None:
            raise RuntimeError("pnpm_required")
        # Playwright can include request headers in a failed API call log.
        env.pop("FORCE_COLOR", None)
        env["NO_COLOR"] = "1"
        print("app_e2e: isolated services ready", flush=True)
        with subprocess.Popen(
            [
                executable,
                "exec",
                "playwright",
                "test",
                "--config",
                "playwright.app.config.ts",
                *browser_args,
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        ) as process:
            assert process.stdout is not None
            for line in process.stdout:
                print(redact_browser_line(line), end="", flush=True)
            return process.wait()
    finally:
        if server is not None:
            server.should_exit = True
        if worker is not None:
            worker.join(10)
        stopped = worker is None or not worker.is_alive()
        if listener is not None and stopped:
            listener.close()
        if stopped:
            engine.dispose()
            if created:
                with admin.begin() as connection:
                    connection.execute(DropSchema(schema, cascade=True))
            for path in [credentials, delivery]:
                path.unlink(missing_ok=True)
            shutil.rmtree(private / "lab-pki", ignore_errors=True)
            if private.exists():
                private.rmdir()
            print(
                "app_e2e: owned resources cleaned"
                if created
                else "app_e2e: no test schema was created",
                flush=True,
            )
        else:
            raise RuntimeError("test_service_cleanup_incomplete")
        admin.dispose()


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except Exception as error:
        print("error: app_e2e_failed; inspect sanitized test output and test DB readiness")
        print(describe_setup_error(error), file=sys.stderr, flush=True)
        raise SystemExit(1) from None
