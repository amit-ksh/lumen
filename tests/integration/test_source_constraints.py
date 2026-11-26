from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import transaction
from mediguard_api.demo.bundle import TENANT_ID, generate_bundle
from mediguard_api.sensors.models import SensorCredential
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sources.models import SourceSession
from mediguard_api.tenancy.repository import TenantScope
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from tests.conftest import legacy_columns, legacy_segment_reads, migration_config
from tests.integration.test_source_sessions import another_sensor, register

pytestmark = pytest.mark.postgres


def values(env):
    response = register(env)
    assert response.status_code == 200
    with transaction(env.auth.engine) as session:
        source = session.scalar(
            select(SourceSession).where(
                SourceSession.tenant_id == env.auth.scope.tenant_id,
                SourceSession.id == UUID(response.json()["source"]["id"]),
            )
        )
        return {
            column.name: getattr(source, column.name) for column in SourceSession.__table__.columns
        }


@pytest.mark.parametrize("target", ["tenant", "sensor", "segment", "credential"])
def test_composite_source_ownership_constraints_reject_foreign_or_same_tenant_mismatches(
    sensor_env, target
):
    env = sensor_env
    copied = values(env)
    copied.update(id=uuid4(), simulation_run_id=uuid4())
    if target == "tenant":
        copied["tenant_id"] = env.auth.foreign_scope.tenant_id
    elif target == "sensor":
        copied["sensor_id"] = uuid4()
    elif target == "segment":
        copied["capture_segment_id"] = uuid4()
    else:
        other = another_sensor(env)
        copied["created_credential_id"] = env.auth.app.state.sensor_proofs.locate(
            other["token"]
        ).credential_id
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.add(SourceSession(**copied))
        session.flush()
    assert error.value.orig.sqlstate == "23503"


@pytest.mark.parametrize("run", [None, "explicit"])
def test_default_and_explicit_replay_keys_have_database_uniqueness(sensor_env, run):
    env = sensor_env
    copied = values(env)
    if run:
        copied["simulation_run_id"] = uuid4()
        with transaction(env.auth.engine) as session:
            session.add(SourceSession(**{**copied, "id": uuid4()}))
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.add(SourceSession(**{**copied, "id": uuid4()}))
        session.flush()
    assert error.value.orig.diag.constraint_name == "uq_source_sessions_replay_identity"


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_type", "zeek"),
        ("provenance", "production"),
        ("record_count", 0),
        ("record_count", 10001),
        ("manifest_sha256", "invalid"),
        ("fixture_id", "../unreviewed"),
    ],
)
def test_database_rejects_out_of_profile_or_unbounded_source_snapshots(sensor_env, field, value):
    copied = values(sensor_env)
    copied.update(id=uuid4(), simulation_run_id=uuid4())
    copied[field] = value
    with pytest.raises(IntegrityError) as error, transaction(sensor_env.auth.engine) as session:
        session.add(SourceSession(**copied))
        session.flush()
    assert error.value.orig.sqlstate == "23514"


def test_source_retains_creation_credential_and_refuses_its_deletion(sensor_env):
    env = sensor_env
    copied = values(env)
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(
            delete(SensorCredential).where(
                SensorCredential.tenant_id == env.auth.scope.tenant_id,
                SensorCredential.id == copied["created_credential_id"],
            )
        )


def test_prior_schema_seed_and_audit_survive_upgrade_with_no_drift(
    raw_pg_engine, original_demo_producer, monkeypatch
):
    import secrets

    engine = raw_pg_engine
    legacy_segment_reads(monkeypatch)
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), "0007_baselines")
    proofs = SensorProofs(secrets.token_hex(32))
    target = secrets.token_hex(32)
    bundle = generate_bundle(proofs, target)
    scope = TenantScope(TENANT_ID)
    with (
        legacy_columns(engine, "mapping_revisions", "erasure_id"),
        legacy_columns(engine, "devices", "erasure_id"),
        legacy_columns(engine, "capture_segments", "updated_at"),
        transaction(engine) as session,
    ):
        original_demo_producer(
            session, bundle, proofs, Passwords(), target, datetime(2026, 11, 5, tzinfo=UTC)
        )
        before = verify_chain(session, scope)
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(engine) as session:
        after = verify_chain(session, scope)
        assert before.valid and after.valid and before.checked_count == after.checked_count
        assert not list(
            session.scalars(select(SourceSession.id).where(SourceSession.tenant_id == TENANT_ID))
        )
