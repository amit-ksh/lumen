"""Real PostgreSQL tests use a separate test DB and owned random schemas only."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.pool import NullPool, QueuePool
from sqlalchemy.schema import CreateSchema, DropSchema

ROOT = Path(__file__).resolve().parents[1]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--require-postgres", action="store_true", help="Fail if test DB is unavailable"
    )


def legacy_segment_reads(patch: Any) -> None:
    """Segments gained lifecycle columns at 0055 (ADR-0062); devices gained erasure_id at 0043.

    A database stopped at an older revision cannot answer the current ORM's full segment SELECT,
    so a producer reproduced for that revision only proves the segment exists (tenant scoped).
    """
    from mediguard_api.errors import ApiError
    from mediguard_api.inventory.models import CaptureSegment
    from sqlalchemy import select

    def exists(session, scope, segment_id):
        found = session.scalar(
            select(CaptureSegment.id).where(
                CaptureSegment.tenant_id == scope.tenant_id, CaptureSegment.id == segment_id
            )
        )
        if found is None:
            raise ApiError(404, "not_found", "Resource not found")
        return found

    for module in ("inventory", "sensors", "identity", "baselines"):
        patch.setattr(f"mediguard_api.{module}.service.writable_segment", exists)

    # Devices gained erasure_id at 0043 (device erasure); an older database cannot answer it.
    from mediguard_api.inventory.models import Device
    from sqlalchemy.orm import defer

    def device(session, scope, device_id):
        found = session.scalar(
            select(Device)
            .options(defer(Device.erasure_id))
            .where(Device.tenant_id == scope.tenant_id, Device.id == device_id)
        )
        if found is None:
            raise ApiError(404, "not_found", "Resource not found")
        return found

    for module in ("inventory", "identity", "baselines"):
        patch.setattr(f"mediguard_api.{module}.service.find_device", device)


def migration_config(connection: Connection) -> Config:
    config = Config(str(ROOT / "apps/api/alembic.ini"))
    config.attributes["connection"] = connection
    return config


def revision_step(
    connection: Connection, revision: str, action: Literal["upgrade", "downgrade"]
) -> None:
    """Exercise one historical index/guard without dropping newer workflow data."""
    assert connection.engine.url.database == "mediguard_test"
    assert re.fullmatch(
        r"mg_test_[a-f0-9]{32}",
        connection.scalar(text("SELECT current_schema()")),
    )
    script = ScriptDirectory.from_config(migration_config(connection)).get_revision(revision)
    assert script is not None
    with Operations.context(MigrationContext.configure(connection)):
        getattr(script.module, action)()


@pytest.fixture
def raw_pg_engine(request: pytest.FixtureRequest) -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env.test").get(
        "TEST_DATABASE_URL"
    )
    if not url:
        if request.config.getoption("--require-postgres"):
            pytest.fail("TEST_DATABASE_URL is required for the PostgreSQL gate", pytrace=False)
        pytest.skip("PostgreSQL gate not requested; run test-db with --require-postgres")
    parsed = make_url(url)
    if (
        parsed.drivername != "postgresql+psycopg"
        or parsed.database != "mediguard_test"
        or parsed.username != "mediguard_test"
        or parsed.host not in {"127.0.0.1", "localhost"}
    ):
        pytest.fail(
            "Integration tests require the isolated loopback mediguard_test DB/user", pytrace=False
        )
    admin = create_engine(
        parsed, poolclass=NullPool, hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    schema = "mg_test_" + uuid4().hex
    assert re.fullmatch(r"mg_test_[a-f0-9]{32}", schema)
    with admin.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(
        parsed,
        poolclass=QueuePool,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )

    @event.listens_for(engine, "connect")
    def configure_test_connection(dbapi_connection, connection_record):  # type: ignore[no-untyped-def]
        with dbapi_connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", (schema,))
            cursor.execute("SELECT set_config('lock_timeout', '5s', false)")
        dbapi_connection.commit()

    try:
        with engine.connect() as connection:
            connection.dialect.default_schema_name = schema
        yield engine
    finally:
        engine.dispose()
        # This fixture created this exact validated schema; no database/volume reset exists.
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()


@pytest.fixture
def pg_engine(raw_pg_engine: Engine) -> Engine:
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    return raw_pg_engine


@contextmanager
def legacy_columns(target: Any, table: str, *columns: str):
    """Write rows as the old producer did: omit columns a later migration added.

    The services under test use the current ORM, whose INSERT lists columns that do not exist
    yet at the revision the database is stopped at. Each omitted column is nullable or
    defaulted, so the statement is valid for the old schema and for the new one.
    """

    def drop(connection, cursor, statement, parameters, context, executemany):
        if not statement.startswith(f"INSERT INTO {table} ") or not isinstance(parameters, dict):
            return statement, parameters
        parameters = dict(parameters)
        for column in columns:
            if column not in parameters:
                continue
            del parameters[column]
            statement, columns_removed = re.subn(rf"{column}, ", "", statement, count=1)
            if not columns_removed:  # the omitted column is the last one listed
                statement, columns_removed = re.subn(rf", {column}\)", ")", statement, count=1)
            statement, values_removed = re.subn(
                rf"%\({column}\)s(::[A-Z ]+)?, ", "", statement, count=1
            )
            if not values_removed:
                statement, values_removed = re.subn(
                    rf", %\({column}\)s(::[A-Z ]+)?\)", ")", statement, count=1
                )
            assert columns_removed == values_removed == 1, statement
        return statement, parameters

    event.listen(target, "before_cursor_execute", drop, retval=True)
    try:
        yield
    finally:
        event.remove(target, "before_cursor_execute", drop)


@pytest.fixture
def original_demo_producer(monkeypatch, request):
    """Reproduce the credential producer used by schema 0006 and 0007 seeds."""
    from mediguard_api.audit.models import AuditHead
    from mediguard_api.demo.service import provision_demo
    from mediguard_api.sensors.models import SensorCredential
    from mediguard_api.sensors.proofs import SensorLocator
    from mediguard_api.sensors.service import IssuedSensor
    from sqlalchemy import insert

    def original_credential(
        session, scope, sensor, actor, proofs, now, *, credential_id=None, prepared_token=None
    ):
        assert credential_id is not None and prepared_token is not None
        assert session.scalar(text("SELECT version_num FROM alembic_version")) in {
            "0006_demo_seed",
            "0007_baselines",
        }
        token = prepared_token.get_secret_value()
        assert proofs.locate(token) == SensorLocator(scope.tenant_id, sensor.id, credential_id)
        session.execute(
            insert(SensorCredential.__table__).values(
                id=credential_id,
                tenant_id=scope.tenant_id,
                sensor_id=sensor.id,
                token_hash=proofs.stored_hash(token),
                key_id=proofs.key_id,
                created_at=now,
                created_by_user_id=actor,
            )
        )
        return IssuedSensor(sensor, prepared_token)

    def original_tenant(session, *, tenant_id, slug, display_name):
        # Schemas 0006/0007 have no lifecycle_state or mfa_required columns on tenants.
        session.execute(
            text("INSERT INTO tenants (id, slug, display_name) VALUES (:id, :slug, :name)"),
            {"id": tenant_id, "slug": slug, "name": display_name},
        )
        session.add(AuditHead(tenant_id=tenant_id))
        session.flush()

    # The seed's mapping revisions predate the later erasure_id column (mapping_revisions).
    legacy = legacy_columns(Engine, "mapping_revisions", "erasure_id")
    legacy.__enter__()
    request.addfinalizer(lambda: legacy.__exit__(None, None, None))
    legacy_segment_reads(monkeypatch)
    monkeypatch.setattr("mediguard_api.demo.service.create_tenant", original_tenant)
    monkeypatch.setattr("mediguard_api.sensors.service.issue_credential", original_credential)
    monkeypatch.setattr("mediguard_api.sensors.service.schedule_enrollment", lambda *args: None)
    return provision_demo
