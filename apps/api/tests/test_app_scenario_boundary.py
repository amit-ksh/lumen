"""A browser fixture producer must never connect to a non-test target."""

from contextlib import contextmanager
from secrets import token_hex

import pytest
from mediguard_api.demo.bundle import generate_bundle
from mediguard_api.factory import create_app
from mediguard_api.sensors.proofs import SensorProofs
from sqlalchemy import create_engine

from scripts.app_e2e import RUNTIME_ENVIRONMENT, browser_environment
from scripts.app_scenarios import prepare
from scripts.export_openapi import SchemaSettings


@pytest.mark.parametrize(
    "target",
    [
        "sqlite://",
        "postgresql+psycopg://mediguard@127.0.0.1/mediguard_test",
        "postgresql+psycopg://mediguard_test@127.0.0.1/mediguard_dev",
        "postgresql+psycopg://mediguard_test@unreachable.invalid/mediguard_test",
    ],
)
def test_scenario_setup_refuses_every_non_test_target_before_connecting(monkeypatch, target):
    engine = create_engine(target)
    app = create_app(SchemaSettings(app_env="test"), engine=engine)
    bundle = generate_bundle(SensorProofs(token_hex(32)), token_hex(32))

    def forbidden():
        raise AssertionError("Non-test target must never be connected")

    monkeypatch.setattr(engine, "connect", forbidden)
    try:
        with pytest.raises(ValueError, match="owned_application_test_required"):
            prepare(app, engine, bundle)
    finally:
        engine.dispose()


def test_browser_child_reads_only_named_runtime_variables_and_never_provider_credentials(
    monkeypatch,
):
    class RuntimeOnly:
        def get(self, name):
            assert name in RUNTIME_ENVIRONMENT, "Unrelated credential must never be read"
            return {"PATH": "synthetic-runtime-path", "SystemRoot": "synthetic-system-path"}.get(
                name
            )

        def __iter__(self):
            raise AssertionError("Do not enumerate or copy the host environment")

        def keys(self):
            raise AssertionError("Do not enumerate or copy the host environment")

    with monkeypatch.context() as patch:
        patch.setattr("scripts.app_e2e.os.environ", RuntimeOnly())
        result = browser_environment()
    assert result == {
        "PATH": "synthetic-runtime-path",
        "SystemRoot": "synthetic-system-path",
        "NEXT_TELEMETRY_DISABLED": "1",
        "AI_ENABLED": "false",
    }


@pytest.mark.parametrize("schema", ["public", "mg_app_e2e_bad", "customer_" + "a" * 32])
def test_scenario_setup_refuses_unowned_schemas_before_any_machine_route(monkeypatch, schema):
    engine = create_engine("postgresql+psycopg://mediguard_test@127.0.0.1/mediguard_test")
    app = create_app(SchemaSettings(app_env="test"), engine=engine)
    bundle = generate_bundle(SensorProofs(token_hex(32)), token_hex(32))

    class Connection:
        def scalar(self, statement):
            return schema

    @contextmanager
    def connection():
        yield Connection()

    def forbidden(*args, **kwargs):
        raise AssertionError("Unowned schema must not receive a machine request")

    monkeypatch.setattr(engine, "connect", connection)
    monkeypatch.setattr("scripts.app_scenarios.TestClient", forbidden)
    try:
        with pytest.raises(ValueError, match="owned_application_schema_required"):
            prepare(app, engine, bundle)
    finally:
        engine.dispose()
