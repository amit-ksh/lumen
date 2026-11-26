import secrets
from datetime import UTC, datetime
from ipaddress import ip_address
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.passwords import Passwords
from mediguard_api.baselines.models import Baseline, BaselinePeer, BaselineRevision, BaselineService
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.demo.bundle import TENANT_ID, generate_bundle
from mediguard_api.demo.models import DemoSeedRun
from mediguard_api.inventory.schemas import DeviceCreate, SegmentCreate
from mediguard_api.inventory.service import create_device, create_segment
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.tenancy.repository import TenantScope
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import legacy_columns, legacy_segment_reads, migration_config
from tests.integration.baseline_support import body, publish

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    "target",
    [
        "device",
        "segment",
        "baseline",
        "owner",
        "approver",
        "peer_revision",
        "peer_device",
        "service_revision",
    ],
)
def test_every_baseline_foreign_tenant_reference_is_constrained(inventory_env, target):
    env = inventory_env
    local = publish(env)
    auth = env.auth
    with transaction(auth.engine) as session:
        segment = create_segment(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            SegmentCreate(slug="foreign-a", name="Fictional", capture_scope="Synthetic only"),
            auth.clock(),
            uuid4(),
        )
        device = create_device(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            DeviceCreate(asset_tag="FOREIGN-01", name="Fictional", profile="other"),
            auth.clock(),
            uuid4(),
        )
        foreign = publish_baseline(
            session,
            auth.foreign_scope,
            auth.ids["foreign"],
            device.id,
            segment.id,
            BaselinePublish.model_validate(body()),
            auth.clock(),
            uuid4(),
        )
    with pytest.raises(IntegrityError), transaction(auth.engine) as session:
        if target in {"device", "segment"}:
            row = Baseline(
                tenant_id=auth.scope.tenant_id,
                device_id=device.id if target == "device" else UUID(env.device["id"]),
                capture_segment_id=segment.id if target == "segment" else UUID(env.segment["id"]),
                version=1,
                created_at=auth.clock(),
            )
        elif target in {"baseline", "owner", "approver"}:
            row = BaselineRevision(
                tenant_id=auth.scope.tenant_id,
                baseline_id=foreign.baseline_id
                if target == "baseline"
                else UUID(local["baseline_id"]),
                version=2,
                state="active",
                rationale="Synthetic invalid foreign reference",
                owner_user_id=auth.ids["foreign"] if target == "owner" else auth.ids["admin"],
                approved_by_user_id=auth.ids["foreign"]
                if target == "approver"
                else auth.ids["admin"],
                recorded_at=auth.clock(),
                effective_from=auth.clock(),
                peer_count=0,
                service_count=0,
            )
        elif target in {"peer_revision", "peer_device"}:
            row = BaselinePeer(
                tenant_id=auth.scope.tenant_id,
                revision_id=foreign.id if target == "peer_revision" else UUID(local["id"]),
                address=ip_address("198.51.100.99"),
                peer_device_id=device.id if target == "peer_device" else None,
            )
        else:
            row = BaselineService(
                tenant_id=auth.scope.tenant_id, revision_id=foreign.id, transport="icmp"
            )
        session.add(row)
        session.flush()
    with transaction(auth.engine) as session:
        assert verify_chain(session, auth.scope).valid


def test_service_peer_must_belong_to_same_revision(inventory_env):
    env = inventory_env
    first = publish(env)
    second = publish(env, expected_version=1, peers=[{"address": "198.51.100.30"}], services=[])
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.add(
            BaselineService(
                tenant_id=env.auth.scope.tenant_id,
                revision_id=UUID(second["id"]),
                peer_address=ip_address(first["peers"][0]["address"]),
                transport="tcp",
                port=443,
            )
        )
        session.flush()


@pytest.mark.parametrize("scoped", [True, False])
def test_nulls_not_distinct_prevents_duplicate_service_tuples(inventory_env, scoped):
    env = inventory_env
    first = publish(env, services=[{"transport": "icmp"}])
    values = dict(
        tenant_id=env.auth.scope.tenant_id,
        revision_id=UUID(first["id"]),
        transport="icmp",
        peer_address=ip_address("198.51.100.20") if scoped else None,
    )
    if scoped:
        with transaction(env.auth.engine) as session:
            session.add(BaselineService(**values))
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.add(BaselineService(**values))
        session.flush()


@pytest.mark.parametrize(
    "values",
    [
        {"transport": "tcp", "port": None},
        {"transport": "udp", "port": 65536},
        {"transport": "icmp", "port": 8},
        {"transport": "unknown", "port": 0},
    ],
)
def test_database_port_semantics_cannot_be_bypassed(inventory_env, values):
    env = inventory_env
    first = publish(env)
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.add(
            BaselineService(
                tenant_id=env.auth.scope.tenant_id, revision_id=UUID(first["id"]), **values
            )
        )
        session.flush()


def test_revisions_and_annotations_cannot_be_cascade_deleted(inventory_env):
    env = inventory_env
    first = publish(env)
    for model, identifier in [(Baseline, first["baseline_id"]), (BaselineRevision, first["id"])]:
        with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
            session.execute(
                model.__table__.delete().where(
                    model.tenant_id == env.auth.scope.tenant_id, model.id == UUID(identifier)
                )
            )


def test_baseline_upgrade_preserves_prior_seed_and_audit(
    raw_pg_engine, original_demo_producer, monkeypatch
):
    engine = raw_pg_engine
    legacy_segment_reads(monkeypatch)
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), "0006_demo_seed")
    proofs, target = SensorProofs(secrets.token_hex(32)), secrets.token_hex(32)
    bundle = generate_bundle(proofs, target)
    now = datetime(2026, 11, 5, tzinfo=UTC)
    scope = TenantScope(TENANT_ID)
    with (
        legacy_columns(engine, "mapping_revisions", "erasure_id"),
        legacy_columns(engine, "devices", "erasure_id"),
        legacy_columns(engine, "capture_segments", "updated_at"),
        transaction(engine) as session,
    ):
        original_demo_producer(session, bundle, proofs, Passwords(), target, now)
        before = verify_chain(session, scope)
        expected = session.scalar(
            select(DemoSeedRun.bundle_digest).where(
                DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == "lab-v1"
            )
        )
    with engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(engine) as session:
        after = verify_chain(session, scope)
        assert after.valid and after.checked_count == before.checked_count
        assert (
            session.scalar(
                select(DemoSeedRun.bundle_digest).where(
                    DemoSeedRun.tenant_id == TENANT_ID, DemoSeedRun.seed_version == "lab-v1"
                )
            )
            == expected
        )
        assert (
            list(session.scalars(select(Baseline.id).where(Baseline.tenant_id == TENANT_ID))) == []
        )


@pytest.mark.parametrize("limit", [None, 1, 2**63 - 1])
def test_connection_limit_storage_preserves_exact_counter_range(inventory_env, limit):
    env = inventory_env
    policy = publish(env)
    with transaction(env.auth.engine) as session:
        revision = session.get(BaselineRevision, UUID(policy["id"]))
        assert revision is not None and revision.connection_byte_limit is None
        revision.connection_byte_limit = limit
    with transaction(env.auth.engine) as session:
        row = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == env.auth.scope.tenant_id,
                BaselineRevision.id == UUID(policy["id"]),
            )
        )
        assert row is not None and row.connection_byte_limit == limit


@pytest.mark.parametrize("limit,state", [(0, "active"), (-1, "active"), (1, "retired")])
def test_connection_limit_rejects_invalid_value_or_retired_policy(inventory_env, limit, state):
    env = inventory_env
    policy = publish(env)
    with pytest.raises(IntegrityError) as rejected, transaction(env.auth.engine) as session:
        session.execute(
            text(
                "UPDATE baseline_revisions SET connection_byte_limit=:limit,state=:state "
                "WHERE tenant_id=:tenant AND id=:id"
            ),
            {
                "limit": limit,
                "state": state,
                "tenant": env.auth.scope.tenant_id,
                "id": UUID(policy["id"]),
            },
        )
    assert rejected.value.orig.sqlstate == "23514"
    with transaction(env.auth.engine) as session:
        row = session.get(BaselineRevision, UUID(policy["id"]))
        assert row is not None and row.connection_byte_limit is None


def test_empty_connection_limit_upgrade_preserves_existing_policy(inventory_env):
    env = inventory_env
    policy = publish(env)
    with env.auth.engine.begin() as connection:
        statement = text(
            "SELECT to_jsonb(b) - 'connection_byte_limit' - 'domain_count' - 'erasure_id' "
            "FROM baseline_revisions b"
        )
        original = connection.scalars(statement).all()
        command.downgrade(migration_config(connection), "0030_investigation_erasure")
        assert (
            connection.scalars(text("SELECT to_jsonb(b) FROM baseline_revisions b")).all()
            == original
        )
        command.upgrade(migration_config(connection), "head")
        assert connection.scalars(statement).all() == original
        assert connection.scalar(
            text("SELECT bool_and(connection_byte_limit IS NULL) FROM baseline_revisions")
        )
        command.check(migration_config(connection))
    with transaction(env.auth.engine) as session:
        row = session.get(BaselineRevision, UUID(policy["id"]))
        assert row is not None and row.connection_byte_limit is None


def test_approved_connection_limit_prevents_loss_on_downgrade(inventory_env):
    env = inventory_env
    policy = publish(env)
    with transaction(env.auth.engine) as session:
        row = session.get(BaselineRevision, UUID(policy["id"]))
        assert row is not None
        row.connection_byte_limit = 1000
    with (
        pytest.raises(RuntimeError, match="Approved volume limits"),
        env.auth.engine.begin() as connection,
    ):
        command.downgrade(migration_config(connection), "0030_investigation_erasure")
    with env.auth.engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert (
            connection.scalar(
                text(
                    "SELECT connection_byte_limit FROM baseline_revisions "
                    "WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": env.auth.scope.tenant_id, "id": UUID(policy["id"])},
            )
            == 1000
        )
