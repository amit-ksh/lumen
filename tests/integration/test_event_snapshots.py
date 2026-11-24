from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.baselines.models import BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate, MappingPublish
from mediguard_api.inventory.service import create_device, create_mapping, publish_mapping
from mediguard_api.sensors.models import SensorCredential
from mediguard_api.sources.models import SourceSession
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.exc import DataError, IntegrityError

from tests.conftest import migration_config
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_source_sessions import another_sensor, register

pytestmark = pytest.mark.postgres


def configuration(env, source, *, count=1, baseline="active"):
    """Publish deterministic synthetic history with an injected pre-observation clock."""
    at = source_time(source) - timedelta(seconds=10)
    devices, revisions = [], []
    with transaction(env.auth.engine) as session:
        for index in range(count):
            device = create_device(
                session,
                env.auth.scope,
                env.auth.ids["admin"],
                DeviceCreate(
                    asset_tag=f"SYN-{index}",
                    name="Fictional source monitor",
                    profile="patient_monitor",
                ),
                at,
                uuid4(),
            )
            mapping = create_mapping(
                session,
                env.auth.scope,
                env.auth.ids["admin"],
                MappingCreate(
                    device_id=device.id,
                    capture_segment_id=UUID(env.segment["id"]),
                    address="192.0.2.11",
                    identity_confidence="high",
                    effective_from=at,
                    rationale="Synthetic fixture historical publication",
                ),
                at,
                uuid4(),
            )
            revision = session.scalar(
                select(MappingRevision).where(
                    MappingRevision.tenant_id == env.auth.scope.tenant_id,
                    MappingRevision.mapping_id == mapping.id,
                )
            )
            devices.append(device.id)
            revisions.append(revision.id)
            if baseline != "missing":
                scheduled = baseline == "not_yet_effective"
                if baseline == "retired":
                    publish_baseline(
                        session,
                        env.auth.scope,
                        env.auth.ids["admin"],
                        device.id,
                        UUID(env.segment["id"]),
                        BaselinePublish(
                            expected_version=0,
                            peers=[],
                            services=[],
                            rationale="Synthetic initial fixture approval",
                        ),
                        at,
                        uuid4(),
                    )
                publish_baseline(
                    session,
                    env.auth.scope,
                    env.auth.ids["admin"],
                    device.id,
                    UUID(env.segment["id"]),
                    BaselinePublish(
                        expected_version=1 if baseline == "retired" else 0,
                        peers=[],
                        services=[],
                        state="retired" if baseline == "retired" else "active",
                        effective_from=source_time(source) + timedelta(seconds=1)
                        if scheduled
                        else at,
                        effective_until=source_time(source) if baseline == "expired" else None,
                        rationale="Synthetic fixture historical approval",
                    ),
                    at,
                    uuid4(),
                )
    return devices, revisions


@pytest.mark.parametrize("reason", ["active", "missing", "not_yet_effective", "expired", "retired"])
def test_original_event_time_selects_configuration_and_preserves_inactive_reason(
    sensor_env, reason
):
    env = sensor_env
    source = register(env).json()["source"]
    devices, mappings = configuration(env, source, baseline=reason)
    baseline_context_reads = []

    def observe_context_read(connection, cursor, statement, parameters, context, executemany):
        # The configuration-erasure fence is one separate EXISTS probe, not a context read.
        if "retention_configuration_erasures" in statement.lower():
            return
        if any(
            table in statement.lower()
            for table in (
                "from baselines",
                "from baseline_revisions",
                "from devices",
            )
        ):
            baseline_context_reads.append(1)

    event.listen(env.auth.engine, "before_cursor_execute", observe_context_read)
    try:
        first = send(env, body(source))
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", observe_context_read)
    assert first.status_code == 200, first.text
    assert len(baseline_context_reads) == 1
    with transaction(env.auth.engine) as session:
        item = session.scalar(
            select(NetworkEvent).where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
        )
        assert item.device_id == devices[0] and item.mapping_revision_id == mappings[0]
        assert item.identity_status == "resolved" and item.identity_confidence == "high"
        assert item.baseline_reason == reason
        assert (item.baseline_revision_id is not None) == (
            reason not in {"missing", "not_yet_effective"}
        )
        assert (item.baseline_id is not None) == (reason != "missing")
        assert item.candidate_count_lower_bound == 1 and not item.candidates_truncated
        assert session.scalar(select(func.count()).select_from(EventIdentityCandidate)) == 1
        if item.baseline_revision_id:
            policy = session.scalar(
                select(BaselineRevision).where(
                    BaselineRevision.tenant_id == item.tenant_id,
                    BaselineRevision.id == item.baseline_revision_id,
                )
            )
            assert policy.effective_from <= item.observed_at < item.received_at


def test_ambiguous_candidates_are_durable_without_guessed_identity(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    _, mappings = configuration(env, source, count=2)
    mapping_reads = []

    def observe_mapping_read(connection, cursor, statement, parameters, context, executemany):
        if "retention_configuration_erasures" in statement.lower():
            return  # the erasure fence probe, not a context read
        if "from mapping_revisions" in statement.lower():
            mapping_reads.append(1)

    event.listen(env.auth.engine, "before_cursor_execute", observe_mapping_read)
    try:
        assert send(env, body(source)).status_code == 200
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", observe_mapping_read)
    assert len(mapping_reads) == 1
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        assert item.identity_status == "ambiguous" and item.device_id is None
        assert item.mapping_revision_id is None and item.baseline_revision_id is None
        assert (
            item.baseline_reason == "identity_unresolved" and item.identity_confidence == "unknown"
        )
        assert item.candidate_count_lower_bound == 2 and not item.candidates_truncated
        candidates = dict(
            session.execute(
                select(
                    EventIdentityCandidate.mapping_revision_id, EventIdentityCandidate.mapping_id
                ).where(
                    EventIdentityCandidate.tenant_id == env.auth.scope.tenant_id,
                    EventIdentityCandidate.event_id == item.id,
                )
            ).all()
        )
        expected = dict(
            session.execute(
                select(MappingRevision.id, MappingRevision.mapping_id).where(
                    MappingRevision.tenant_id == env.auth.scope.tenant_id,
                    MappingRevision.id.in_(mappings),
                )
            ).all()
        )
        assert set(candidates) == set(mappings) and candidates == expected


def test_retry_never_resnapshots_after_configuration_becomes_available(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    payload = body(source)
    first = send(env, payload).json()
    configuration(env, source)
    assert send(env, payload).json() == first
    assert send(env, body(source)).json()["duplicate_count"] == 1
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        assert item.device_id is None and item.identity_status == "unknown"
        assert session.scalar(select(func.count()).select_from(EventIdentityCandidate)) == 0


def test_later_mapping_retirement_preserves_pre_retirement_event_attribution(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    devices, revisions = configuration(env, source)
    with transaction(env.auth.engine) as session:
        revision = session.scalar(
            select(MappingRevision).where(
                MappingRevision.id == revisions[0],
                MappingRevision.tenant_id == env.auth.scope.tenant_id,
            )
        )
        publish_mapping(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            revision.mapping_id,
            MappingPublish(
                version=1,
                address="192.0.2.12",
                identity_confidence="low",
                state="retired",
                effective_from=env.auth.clock(),
                rationale="Synthetic later mapping retirement",
            ),
            env.auth.clock(),
            uuid4(),
        )
    assert send(env, body(source)).status_code == 200
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(NetworkEvent))
        assert item.device_id == devices[0] and item.mapping_revision_id == revisions[0]


@pytest.mark.parametrize(
    "change",
    [
        {"tenant_id": uuid4()},
        {"capture_segment_id": uuid4()},
        {"accepted_credential_id": uuid4()},
        {"device_id": uuid4()},
        {"mapping_id": uuid4()},
        {"mapping_revision_id": uuid4()},
        {"baseline_id": uuid4()},
        {"baseline_revision_id": uuid4()},
        {"duration_ms": -1},
        {"origin_bytes": -1},
        {"origin_bytes": 2**63},
        {"origin_port": 65536},
        {"source_type": "zeek"},
        {"service": "http"},
        {"time_quality": "trusted"},
        {"identity_status": "unknown"},
        {"schema_version": 2},
        {"fingerprint_version": 2},
    ],
)
def test_database_rejects_invalid_event_parent_and_fact_shapes(sensor_env, change):
    env = sensor_env
    source = register(env).json()["source"]
    configuration(env, source)
    ack = send(env, body(source)).json()
    event_id = UUID(ack["results"][0]["event_id"])
    with pytest.raises((IntegrityError, DataError)):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(NetworkEvent)
                .where(
                    NetworkEvent.tenant_id == env.auth.scope.tenant_id, NetworkEvent.id == event_id
                )
                .values(**change)
            )


def test_same_tenant_foreign_sensor_source_binding_is_rejected_by_database(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    assert send(env, body(source)).status_code == 200
    other = another_sensor(env)
    with transaction(env.auth.engine) as session:
        credential = session.scalar(
            select(SensorCredential.id).where(
                SensorCredential.tenant_id == env.auth.scope.tenant_id,
                SensorCredential.sensor_id == UUID(other["sensor"]["id"]),
            )
        )
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(NetworkEvent)
                .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
                .values(
                    sensor_id=UUID(other["sensor"]["id"]),
                    accepted_credential_id=credential,
                )
            )


def test_source_and_event_deletion_cannot_orphan_receipts_or_jobs(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    assert send(env, body(source)).status_code == 200
    for model in (NetworkEvent, SourceSession, IngestBatch):
        with pytest.raises(IntegrityError):
            with transaction(env.auth.engine) as session:
                session.execute(delete(model).where(model.tenant_id == env.auth.scope.tenant_id))


def test_empty_schema_roundtrip_migration_keeps_prior_schema_consistent(pg_engine):
    with pg_engine.begin() as connection:
        command.downgrade(migration_config(connection), "0008_source_sessions")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))


def test_same_tenant_other_device_baseline_cannot_be_attached_to_event(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    configuration(env, source)
    assert send(env, body(source)).status_code == 200
    with transaction(env.auth.engine) as session:
        other = create_device(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            DeviceCreate(
                asset_tag="OTHER",
                name="Other fictional monitor",
                profile="patient_monitor",
            ),
            env.auth.clock(),
            uuid4(),
        )
        revision = publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            other.id,
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=0,
                peers=[],
                services=[],
                rationale="Synthetic other device approval",
            ),
            env.auth.clock(),
            uuid4(),
        )
        baseline_id, revision_id = revision.baseline_id, revision.id
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(NetworkEvent)
                .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
                .values(baseline_id=baseline_id, baseline_revision_id=revision_id)
            )


def test_batch_outcomes_and_jobs_cannot_reference_event_from_other_source(sensor_env):
    env = sensor_env
    first_source = register(env).json()["source"]
    second_source = register(env, simulation_run_id=str(uuid4())).json()["source"]
    assert send(env, body(first_source)).status_code == 200
    second = send(env, body(second_source)).json()
    other_id = UUID(second["results"][0]["event_id"])
    for model in (IngestResult, EvaluationJob):
        with pytest.raises(IntegrityError):
            with transaction(env.auth.engine) as session:
                session.execute(
                    update(model)
                    .where(
                        model.tenant_id == env.auth.scope.tenant_id,
                        model.source_session_id == UUID(first_source["id"]),
                    )
                    .values(event_id=other_id)
                )


def test_prior_source_schema_upgrade_preserves_registered_identity(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0008_source_sessions")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    assert register(env).json()["source"] == source
    assert send(env, body(source)).json()["accepted_count"] == 1
