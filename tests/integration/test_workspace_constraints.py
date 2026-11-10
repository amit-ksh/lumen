"""Tenant/FK/check constraints and prior-schema preservation in real PostgreSQL."""

import secrets
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import TENANT_ID, decode_bundle
from mediguard_api.demo.models import DemoSeedRun
from mediguard_api.demo.private_files import read_private
from mediguard_api.demo.service import seed_with_delivery
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapEpisode, SensorGapIncident
from mediguard_api.detection.models import AlertMatch, NetworkAlert, NetworkIncident, RuleEvaluation
from mediguard_api.detection.temporal_models import FailureWindowSnapshot, FailureWindowWitness
from mediguard_api.factory import create_app
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.repository import TenantScope
from mediguard_api.workspace.models import WorkspaceSettings
from sqlalchemy import inspect, select
from sqlalchemy.exc import DBAPIError

from scripts.app_scenarios import prepare
from scripts.export_openapi import SchemaSettings
from tests.conftest import migration_config
from tests.integration.auth_support import AuthEnvironment

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"version": 0}, "23514"),
        ({"version": -1}, "23514"),
        ({"display_label": ""}, "23514"),
        ({"display_label": " label "}, "23514"),
        ({"display_label": "X" * 101}, "22001"),
        ({"display_label": "private\nlabel"}, "23514"),
        ({"display_label": "private\u0085label"}, "23514"),
        ({"updated_at": None}, "23502"),
        ({"updated_by": "foreign"}, "23503"),
    ],
)
def test_workspace_constraints_reject_invalid_or_foreign_approval(
    auth_env: AuthEnvironment,
    changes: dict,
    code: str,
) -> None:
    env = auth_env
    values = {
        "tenant_id": env.scope.tenant_id,
        "updated_by": env.ids["admin"],
        "updated_at": env.clock(),
        "version": 1,
        "display_label": "Fictional label",
        **changes,
    }
    if values["updated_by"] == "foreign":
        values["updated_by"] = env.ids["foreign"]
    with pytest.raises(DBAPIError) as failure, transaction(env.engine) as session:
        session.add(WorkspaceSettings(**values))
        session.flush()
    assert failure.value.orig.sqlstate == code


def test_0018_upgrade_preserves_actual_seed_source_rule_evidence_and_chain(pg_engine, tmp_path):
    # Prepare real metadata/rule facts using the reviewed producer, then remove
    # only the new empty table to exercise the exact prior-schema upgrade.
    now = datetime(2026, 11, 10, 12, tzinfo=UTC)
    settings = SchemaSettings(
        app_env="test",
        database_url=None,
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
        session_cookie_secure=False,
        api_allowed_hosts=["127.0.0.1"],
    )
    private = tmp_path / "private" / "migration.json"
    with transaction(pg_engine) as session:
        seed_with_delivery(
            session,
            private,
            SensorProofs(settings.sensor_token_pepper.get_secret_value()),
            Passwords(),
            secrets.token_hex(32),
            now - timedelta(seconds=181),
        )
    app = create_app(settings, engine=pg_engine)
    app.state.auth.clock = lambda: now
    prepared = prepare(app, pg_engine, decode_bundle(read_private(private)))
    assert (prepared.events, prepared.replayed, prepared.completed_sources) == (11, 11, 2)
    models = [
        DemoSeedRun,
        SourceSession,
        SourceCompletion,
        NetworkEvent,
        RuleEvaluation,
        NetworkAlert,
        AlertMatch,
        NetworkIncident,
        FailureWindowSnapshot,
        FailureWindowWitness,
        SensorGapEpisode,
        SensorGapAlert,
        SensorGapIncident,
        AuditEvent,
        AuditHead,
    ]

    def snapshot():
        with transaction(pg_engine) as session:
            return {
                model.__tablename__: session.execute(
                    select(model.__table__)
                    .where(model.tenant_id == TENANT_ID)
                    .order_by(*model.__table__.primary_key.columns)
                ).all()
                for model in models
            }

    before = snapshot()
    assert all(before[model.__tablename__] for model in models)
    with pg_engine.begin() as connection:
        assert not connection.execute(select(WorkspaceSettings.tenant_id)).first()
        command.downgrade(migration_config(connection), "0017_monitoring_reads")
        assert "workspace_settings" not in inspect(connection).get_table_names()
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert not connection.execute(select(WorkspaceSettings.tenant_id)).first()
    assert snapshot() == before
    with transaction(pg_engine) as session:
        assert verify_chain(session, TenantScope(TENANT_ID)).valid
