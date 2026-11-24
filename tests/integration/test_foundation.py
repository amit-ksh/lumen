import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from alembic import command
from argon2 import PasswordHasher
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    AuditActor,
    AuditMetadata,
    append_audit,
    list_audit_events,
    verify_chain,
)
from mediguard_api.auth.models import BrowserSession, Role, User
from mediguard_api.auth.service import provision_user
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.inventory.schemas import DeviceCreate, MappingCreate, SegmentCreate
from mediguard_api.inventory.service import create_device, create_mapping, create_segment
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.schemas import HeartbeatRequest, SensorCreate
from mediguard_api.sensors.service import accept_heartbeat, authenticate_sensor, create_sensor
from mediguard_api.tenancy.repository import (
    TenantScope,
    create_tenant,
    find_user,
    find_user_by_name,
    list_users,
)
from pydantic import ValidationError
from sqlalchemy import event, inspect, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.conftest import migration_config

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def encoded_credential() -> str:
    return PasswordHasher().hash("fictional-lab-fixture-value")


def tenant(engine: Engine, slug: str = "synthetic-lab") -> TenantScope:
    scope = TenantScope(uuid4())
    with transaction(engine) as session:
        create_tenant(session, tenant_id=scope.tenant_id, slug=slug, display_name="Fictional lab")
    return scope


@contextmanager
def legacy_columns(engine: Engine, table: str, *columns: str):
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
            statement, values_removed = re.subn(
                rf"%\({column}\)s(::[A-Z ]+)?, ", "", statement, count=1
            )
            assert columns_removed == values_removed == 1
        return statement, parameters

    event.listen(engine, "before_cursor_execute", drop, retval=True)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", drop)


def legacy_tenant(engine: Engine, slug: str = "synthetic-lab") -> TenantScope:
    """Insert a tenant with only the columns that exist at every historical revision.

    The current ORM model also writes lifecycle_state and mfa_required, which a database
    stopped at an early revision does not have yet.
    """
    scope = TenantScope(uuid4())
    with transaction(engine) as session:
        session.execute(
            text("INSERT INTO tenants (id, slug, display_name) VALUES (:id, :slug, :name)"),
            {"id": scope.tenant_id, "slug": slug, "name": "Fictional lab"},
        )
        session.add(AuditHead(tenant_id=scope.tenant_id))
    return scope


def append(session: Session, scope: TenantScope, actor: AuditActor | None = None) -> AuditEvent:
    return append_audit(
        session,
        scope,
        actor=actor or AuditActor(actor_type="system"),
        action="user.updated",
        resource_type="user",
        resource_id=uuid4(),
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="synthetic_test", fields_changed=("active",)),
    )


def test_MG011_empty_migration_and_model_drift(pg_engine: Engine) -> None:
    with pg_engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert set(inspect(connection).get_table_names()) == {
            "baseline_domains",
            "audit_anchors",
            "binding_suggestions",
            "dns_retention_runs",
            "external_asset_attributes",
            "identity_retention_runs",
            "import_batches",
            "login_challenges",
            "mfa_recovery_codes",
            "positive_evidence_expiry_observations",
            "sensor_certificates",
            "tenant_lifecycle_events",
            "tenant_oidc_providers",
            "user_external_identities",
            "user_mfa_factors",
            "dns_observations",
            "passive_identity_observations",
            "device_hardware_bindings",
            "device_hardware_binding_revisions",
            "identity_rule_evaluations",
            "signal_alerts",
            "signal_alert_evidence",
            "signal_incidents",
            "signal_incident_alerts",
            "retention_configuration_approvals",
            "retention_configuration_erasures",
            "retention_policy_revisions",
            "retention_runs",
            "session_retention_runs",
            "credential_retention_runs",
            "heartbeat_retention_runs",
            "positive_evidence_expiries",
            "positive_evidence_expiry_cases",
            "positive_evidence_expiry_sources",
            "positive_evidence_erasure_runs",
            "positive_erasure_chunks",
            "saved_filters",
            "saved_filter_retention_policies",
            "saved_filter_retention_runs",
            "saved_filter_expiries",
            "workspace_settings",
            "manual_incidents",
            "manual_incident_alerts",
            "investigation_handles",
            "investigation_hold_revisions",
            "investigation_retirements",
            "investigation_receipts",
            "investigation_history",
            "investigation_notes",
            "heartbeat_gap_jobs",
            "sensor_gap_timers",
            "sensor_visibility_clocks",
            "sensor_gap_episodes",
            "sensor_gap_alerts",
            "sensor_gap_incidents",
            "source_window_clocks",
            "window_admissions",
            "failure_window_anchors",
            "failure_window_snapshots",
            "failure_window_witnesses",
            "alembic_version",
            "tenants",
            "users",
            "audit_heads",
            "audit_events",
            "browser_sessions",
            "auth_rate_buckets",
            "capture_segments",
            "devices",
            "device_mappings",
            "mapping_revisions",
            "sensors",
            "sensor_credentials",
            "sensor_heartbeats",
            "demo_seed_runs",
            "baselines",
            "baseline_revisions",
            "baseline_peers",
            "baseline_services",
            "source_sessions",
            "source_completions",
            "network_events",
            "event_identity_candidates",
            "ingest_batches",
            "ingest_results",
            "evaluation_jobs",
            "rule_definitions",
            "rule_tasks",
            "rule_evaluations",
            "network_alerts",
            "alert_matches",
            "network_incidents",
            "incident_alerts",
        }
        command.check(migration_config(connection))


def test_MG015_prior_schema_upgrade_preserves_users(
    raw_pg_engine: Engine, encoded_credential: str
) -> None:
    tenant_id, user_id = uuid4(), uuid4()
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "0001_tenancy_users")
    with transaction(raw_pg_engine) as session:
        session.execute(
            text("INSERT INTO tenants (id, slug, display_name) VALUES (:id, 'prior-lab', :name)"),
            {"id": tenant_id, "name": "Fictional prior lab"},
        )
        session.add(
            User(
                id=user_id,
                tenant_id=tenant_id,
                username="analyst",
                display_name="Demo",
                password_hash=encoded_credential,
                role=Role.ANALYST,
            )
        )
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    with transaction(raw_pg_engine) as session:
        assert find_user(session, TenantScope(tenant_id), user_id).username == "analyst"
        assert verify_chain(session, TenantScope(tenant_id)).valid
        command.check(migration_config(session.connection()))


def test_MG015_auth_upgrade_preserves_existing_audit_history(raw_pg_engine: Engine) -> None:
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "0002_audit_chain")
    scope = legacy_tenant(raw_pg_engine)
    with transaction(raw_pg_engine) as session:
        previous = append(session, scope).entry_hash
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    with transaction(raw_pg_engine) as session:
        history = list_audit_events(session, scope)
        assert len(history) == 1 and history[0].entry_hash == previous
        assert verify_chain(session, scope).valid
        assert append(session, scope).sequence == 2
        command.check(migration_config(session.connection()))


def test_MG015_inventory_upgrade_preserves_users_sessions_and_audit(
    raw_pg_engine: Engine,
    encoded_credential: str,
) -> None:
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "0003_browser_auth")
    scope = legacy_tenant(raw_pg_engine)
    user_id, session_id = uuid4(), uuid4()
    now = datetime.now(UTC)
    with transaction(raw_pg_engine) as session:
        provision_user(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            user_id=user_id,
            username="prior-admin",
            display_name="Fictional prior admin",
            password_hash=encoded_credential,
            role=Role.ADMIN,
            request_id=uuid4(),
        )
        session.add(
            BrowserSession(
                id=session_id,
                tenant_id=scope.tenant_id,
                user_id=user_id,
                token_hash=sha256(b"synthetic-session-fixture").hexdigest(),
                user_version=1,
                created_at=now,
                authenticated_at=now,
                expires_at=now + timedelta(minutes=30),
            )
        )
        previous = list_audit_events(session, scope)[0].entry_hash
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    with transaction(raw_pg_engine) as session:
        assert find_user(session, scope, user_id).active
        assert (
            session.scalar(
                select(BrowserSession.id).where(
                    BrowserSession.tenant_id == scope.tenant_id, BrowserSession.id == session_id
                )
            )
            == session_id
        )
        assert list_audit_events(session, scope)[0].entry_hash == previous
        assert verify_chain(session, scope).valid
        assert append(session, scope).sequence == 2
        command.check(migration_config(session.connection()))


def test_MG015_sensor_upgrade_preserves_existing_mapping_snapshot_and_audit(
    raw_pg_engine: Engine,
    encoded_credential: str,
) -> None:
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "0004_inventory")
    scope = legacy_tenant(raw_pg_engine)
    actor = uuid4()
    now = datetime.now(UTC)
    with (
        legacy_columns(raw_pg_engine, "mapping_revisions", "erasure_id"),
        transaction(raw_pg_engine) as session,
    ):
        provision_user(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            user_id=actor,
            username="prior-admin",
            display_name="Fictional prior admin",
            password_hash=encoded_credential,
            role=Role.ADMIN,
            request_id=uuid4(),
        )
        segment = create_segment(
            session,
            scope,
            actor,
            SegmentCreate(
                slug="prior-lab", name="Fictional", capture_scope="Synthetic prior fixture"
            ),
            now,
            uuid4(),
        )
        device = create_device(
            session,
            scope,
            actor,
            DeviceCreate(asset_tag="PRIOR-01", name="Fictional", profile="other"),
            now,
            uuid4(),
        )
        mapping = create_mapping(
            session,
            scope,
            actor,
            MappingCreate(
                device_id=device.id,
                capture_segment_id=segment.id,
                address="192.0.2.10",
                identity_confidence="high",
                effective_from=now,
                rationale="Synthetic prior mapping snapshot",
            ),
            now,
            uuid4(),
        )
        # Read with the columns that exist at revision 0004 (erasure_id arrives later).
        expected = tuple(
            session.execute(
                text(
                    "SELECT id, address, rationale FROM mapping_revisions "
                    "WHERE tenant_id = :tenant AND mapping_id = :mapping"
                ),
                {"tenant": scope.tenant_id, "mapping": mapping.id},
            ).one()
        )
        prior = list_audit_events(session, scope)[-1].entry_hash
        count = verify_chain(session, scope).checked_count
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    with transaction(raw_pg_engine) as session:
        revision = session.scalar(
            select(MappingRevision).where(
                MappingRevision.tenant_id == scope.tenant_id, MappingRevision.id == expected[0]
            )
        )
        assert (revision.id, revision.address, revision.rationale) == expected
        assert (
            list_audit_events(session, scope)[-1].entry_hash == prior
            and verify_chain(session, scope).valid
        )
        assert append(session, scope).sequence == count + 1
        command.check(migration_config(session.connection()))


def test_MG015_demo_marker_upgrade_preserves_sensor_credential_and_receipt(
    raw_pg_engine: Engine,
    encoded_credential: str,
    monkeypatch,
) -> None:
    import secrets

    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "0005_sensors")
    scope = legacy_tenant(raw_pg_engine)
    actor = uuid4()
    now = datetime.now(UTC)
    proofs = SensorProofs(secrets.token_hex(32))
    nonce = HeartbeatRequest(heartbeat_id=uuid4())
    # Reproduce the old producer; SYS schedules did not exist at revision 0005.
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.sensors.service.schedule_enrollment", lambda *args: None)
        patch.setattr("mediguard_api.sensors.service.schedule_heartbeat", lambda *args: None)
        # Tenant lifecycle (suspension) did not exist at revision 0005.
        patch.setattr("mediguard_api.sensors.service.require_active", lambda *args: None)
        with (
            legacy_columns(raw_pg_engine, "sensor_credentials", "proof_erasure_run_id"),
            transaction(raw_pg_engine) as session,
        ):
            provision_user(
                session,
                scope,
                actor=AuditActor(actor_type="system"),
                user_id=actor,
                username="prior-admin",
                display_name="Fictional",
                password_hash=encoded_credential,
                role=Role.ADMIN,
                request_id=uuid4(),
            )
            segment = create_segment(
                session,
                scope,
                actor,
                SegmentCreate(
                    slug="prior-fixture",
                    name="Fictional",
                    capture_scope="Synthetic prior fixture only",
                ),
                now,
                uuid4(),
            )
            issued = create_sensor(
                session,
                scope,
                actor,
                SensorCreate(slug="prior-fixture", name="Fictional", capture_segment_id=segment.id),
                proofs,
                now,
                uuid4(),
            )
            raw = issued.token.get_secret_value()
            locator = proofs.locate(raw)
            identity = authenticate_sensor(session, proofs, locator, raw)
            accepted = accept_heartbeat(session, identity, nonce, now)
            token_hash = identity.credential.token_hash
            sensor_id = issued.sensor.id
            prior_hash = list_audit_events(session, scope)[-1].entry_hash
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    with transaction(raw_pg_engine) as session:
        identity = authenticate_sensor(session, proofs, locator, raw)
        assert identity.credential.token_hash == token_hash
        duplicate = accept_heartbeat(session, identity, nonce, now)
        assert duplicate.received_at == accepted.received_at and duplicate.outcome == "duplicate"
        assert (
            session.scalar(
                select(Sensor.heartbeat_sequence).where(
                    Sensor.tenant_id == scope.tenant_id, Sensor.id == sensor_id
                )
            )
            == 1
        )
        assert (
            session.scalar(
                select(SensorHeartbeat.heartbeat_id).where(
                    SensorHeartbeat.tenant_id == scope.tenant_id,
                    SensorHeartbeat.sensor_id == sensor_id,
                )
            )
            == nonce.heartbeat_id
        )
        assert (
            session.scalar(
                select(SensorCredential.id).where(
                    SensorCredential.tenant_id == scope.tenant_id,
                    SensorCredential.sensor_id == sensor_id,
                )
            )
            == locator.credential_id
        )
        assert (
            list_audit_events(session, scope)[-1].entry_hash == prior_hash
            and verify_chain(session, scope).valid
        )
        command.check(migration_config(session.connection()))


@pytest.mark.parametrize("revision", ["0001_tenancy_users", MIGRATION_HEAD])
def test_destructive_downgrade_is_disabled_and_preserves_schema(
    raw_pg_engine: Engine,
    revision: str,
) -> None:
    with raw_pg_engine.begin() as connection:
        command.upgrade(migration_config(connection), revision)
    with (
        pytest.raises(RuntimeError, match="downgrade is disabled"),
        raw_pg_engine.begin() as connection,
    ):
        command.downgrade(migration_config(connection), "base")
    with raw_pg_engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == revision
        assert "users" in inspect(connection).get_table_names()


def test_FR019_tenant_reads_and_username_uniqueness(
    pg_engine: Engine, encoded_credential: str
) -> None:
    a, b = tenant(pg_engine, "lab-a"), tenant(pg_engine, "lab-b")
    ids = [uuid4(), uuid4()]
    for scope, user_id in zip([a, b], ids, strict=True):
        with transaction(pg_engine) as session:
            provision_user(
                session,
                scope,
                actor=AuditActor(actor_type="system"),
                user_id=user_id,
                username="analyst",
                display_name="Fictional analyst",
                password_hash=encoded_credential,
                role=Role.ANALYST,
                request_id=uuid4(),
            )
    with transaction(pg_engine) as session:
        assert find_user(session, a, ids[1]) is None
        assert find_user_by_name(session, a, "analyst").id == ids[0]
        assert [user.id for user in list_users(session, a)] == [ids[0]]
        assert all(event.tenant_id == a.tenant_id for event in list_audit_events(session, a))
        assert verify_chain(session, a).checked_count == 1
    with pytest.raises(IntegrityError), transaction(pg_engine) as session:
        provision_user(
            session,
            a,
            actor=AuditActor(actor_type="system"),
            user_id=uuid4(),
            username="analyst",
            display_name="Duplicate",
            password_hash=encoded_credential,
            role=Role.VIEWER,
            request_id=uuid4(),
        )


def test_FR019_cross_tenant_actor_fk_and_failed_append_roll_back(
    pg_engine: Engine, encoded_credential: str
) -> None:
    a, b = tenant(pg_engine, "lab-a"), tenant(pg_engine, "lab-b")
    foreign_id = uuid4()
    with transaction(pg_engine) as session:
        provision_user(
            session,
            b,
            actor=AuditActor(actor_type="system"),
            user_id=foreign_id,
            username="foreign",
            display_name="Fictional foreign actor",
            password_hash=encoded_credential,
            role=Role.ADMIN,
            request_id=uuid4(),
        )
    with pytest.raises(IntegrityError), transaction(pg_engine) as session:
        append(session, a, AuditActor(actor_type="user", user_id=foreign_id))
    with transaction(pg_engine) as session:
        assert verify_chain(session, a).checked_count == 0
        assert append(session, a).sequence == 1


def test_FR018_domain_mutation_and_audit_rollback_together(
    pg_engine: Engine, encoded_credential: str
) -> None:
    scope = tenant(pg_engine)
    user_id = uuid4()
    with (
        pytest.raises(RuntimeError, match="synthetic interruption"),
        transaction(pg_engine) as session,
    ):
        provision_user(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            user_id=user_id,
            username="rollback",
            display_name="Fictional analyst",
            password_hash=encoded_credential,
            role=Role.ANALYST,
            request_id=uuid4(),
        )
        raise RuntimeError("synthetic interruption")
    with transaction(pg_engine) as session:
        assert find_user(session, scope, user_id) is None
        assert verify_chain(session, scope).checked_count == 0


def test_NFR012_concurrent_appends_serialize_per_tenant(pg_engine: Engine) -> None:
    scope = tenant(pg_engine)
    other = tenant(pg_engine, "other-lab")

    def write_event(_: int) -> int:
        with transaction(pg_engine) as session:
            return append(session, scope).sequence

    with ThreadPoolExecutor(max_workers=4) as workers:
        sequences = list(workers.map(write_event, range(20)))
    assert sorted(sequences) == list(range(1, 21))
    with transaction(pg_engine) as session:
        assert verify_chain(session, scope).model_dump() == {
            "valid": True,
            "checked_count": 20,
            "failure_code": None,
        }
        assert verify_chain(session, other).checked_count == 0
        assert len(list_audit_events(session, scope, after_sequence=18, limit=1)) == 1
        assert list_audit_events(session, other) == []


@pytest.mark.parametrize(
    "tamper,code",
    [
        ("change", "hash_mismatch"),
        ("middle_delete", "sequence_gap"),
        ("tail_delete", "head_mismatch"),
    ],
)
def test_NFR012_tamper_detection(pg_engine: Engine, tamper: str, code: str) -> None:
    scope = tenant(pg_engine)
    with transaction(pg_engine) as session:
        for _ in range(3):
            append(session, scope)
    # Direct privileged SQL simulates corruption outside the append-only application interface.
    with pg_engine.begin() as connection:
        if tamper == "change":
            connection.execute(
                update(AuditEvent)
                .where(AuditEvent.tenant_id == scope.tenant_id, AuditEvent.sequence == 2)
                .values(action="user.deactivated")
            )
        else:
            connection.execute(
                AuditEvent.__table__.delete().where(
                    AuditEvent.tenant_id == scope.tenant_id,
                    AuditEvent.sequence == (2 if tamper == "middle_delete" else 3),
                )
            )
    with transaction(pg_engine) as session:
        result = verify_chain(session, scope)
        assert result.valid is False
        assert result.failure_code == code


def test_verification_limits_missing_head_and_metadata_minimization(pg_engine: Engine) -> None:
    scope = tenant(pg_engine)
    with transaction(pg_engine) as session:
        for _ in range(2):
            append(session, scope)
        assert verify_chain(session, scope, max_entries=1).failure_code == "verification_limit"
        assert verify_chain(session, TenantScope(uuid4())).failure_code == "missing_head"
        with pytest.raises(ValueError):
            list_audit_events(session, scope, limit=101)
    with pytest.raises(ValidationError):
        AuditMetadata.model_validate({"note_body": "untrusted-sentinel"})
    with pytest.raises(ValidationError):
        AuditActor(actor_type="system", user_id=uuid4())


def test_duplicate_audit_sequence_is_rejected(pg_engine: Engine) -> None:
    scope = tenant(pg_engine)
    with transaction(pg_engine) as session:
        event = append(session, scope)
        original_id = event.id
    with pytest.raises(IntegrityError), transaction(pg_engine) as session:
        original = session.scalar(
            select(AuditEvent).where(
                AuditEvent.tenant_id == scope.tenant_id, AuditEvent.id == original_id
            )
        )
        session.add(
            AuditEvent(
                id=uuid4(),
                tenant_id=scope.tenant_id,
                sequence=original.sequence,
                encoding_version=1,
                actor_type="system",
                user_actor_id=None,
                action="user.updated",
                resource_type="user",
                resource_id=uuid4(),
                occurred_at=original.occurred_at,
                request_id=uuid4(),
                details={},
                previous_hash=original.previous_hash,
                entry_hash=original.entry_hash,
            )
        )
    with transaction(pg_engine) as session:
        assert (
            session.scalar(
                select(AuditHead.last_sequence).where(AuditHead.tenant_id == scope.tenant_id)
            )
            == 1
        )
        assert verify_chain(session, scope).valid
