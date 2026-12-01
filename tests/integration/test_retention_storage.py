"""Actual PostgreSQL storage/upgrade guards, not an enabled deletion workflow."""

from datetime import UTC, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from lumen_api.audit.service import verify_chain
from lumen_api.db import MIGRATION_HEAD, Base, transaction
from lumen_api.retention.models import RetentionPolicyRevision, RetentionRun
from lumen_api.sources.models import SourceCompletion, SourceSession
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from tests.conftest import migration_config
from tests.integration.test_source_completion import complete, ready

pytestmark = pytest.mark.postgres


def policy_values(env, **changes):
    return {
        "tenant_id": env.scope.tenant_id,
        "version": 1,
        "completed_source_days": 30,
        "rationale": "Reviewed synthetic source retention",
        "approved_by": env.ids["admin"],
        "approved_at": env.clock(),
        **changes,
    }


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"version": 0}, "23514"),
        ({"completed_source_days": 0}, "23514"),
        ({"completed_source_days": 3651}, "23514"),
        ({"positive_evidence_days": 0}, "23514"),
        ({"positive_evidence_days": 3651}, "23514"),
        ({"configuration_revision_days": 0}, "23514"),
        ({"configuration_revision_days": 3651}, "23514"),
        ({"rationale": "short"}, "23514"),
        ({"rationale": " untrimmed rationale "}, "23514"),
        ({"rationale": "line\u0085break"}, "23514"),
        ({"approved_by": "foreign"}, "23503"),
        ({"approved_at": None}, "23502"),
    ],
)
def test_policy_storage_refuses_foreign_approval_and_invalid_duration(auth_env, changes, code):
    values = policy_values(auth_env, **changes)
    if values["approved_by"] == "foreign":
        values["approved_by"] = auth_env.ids["foreign"]
    with pytest.raises(IntegrityError) as error, transaction(auth_env.engine) as session:
        session.add(RetentionPolicyRevision(**values))
        session.flush()
    assert error.value.orig.sqlstate == code


@pytest.fixture
def source_storage(sensor_env):
    env = sensor_env
    source = ready(env)
    response = complete(env, source)
    assert response.status_code == 200
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
    return env, source, response.json()


def run_values(fixture, **changes):
    env, source, completion = fixture
    ready_at = env.auth.clock()
    eligible = ready_at + timedelta(days=30)
    return {
        "tenant_id": env.auth.scope.tenant_id,
        "id": uuid4(),
        "source_session_id": UUID(source["id"]),
        "completion_id": UUID(completion["id"]),
        "policy_version": 1,
        "retention_days": 30,
        "approved_by": env.auth.ids["admin"],
        "source_ready_at": ready_at,
        "eligible_after": eligible,
        "fenced_at": eligible,
        "available_at": eligible,
        **changes,
    }


@pytest.mark.parametrize(
    "case,code",
    [
        ("invalid_version", "23514"),
        ("foreign_actor", "23503"),
        ("missing_source", "23503"),
        ("missing_completion", "23503"),
        ("disabled_policy", "23503"),
        ("wrong_approved_duration", "23503"),
        ("early_fence", "23514"),
        ("invented_deadline", "23514"),
        ("negative_counter", "23514"),
        ("unfinished_done", "23514"),
        ("lease_without_token", "23514"),
    ],
)
def test_source_expiry_storage_binds_actual_approval_completion_clock_and_progress(
    source_storage, case, code
):
    env, source, completion = source_storage
    values = run_values(source_storage)
    if case == "invalid_version":
        values["version"] = 0
    elif case == "foreign_actor":
        values["approved_by"] = env.auth.ids["foreign"]
    elif case == "missing_source":
        values["source_session_id"] = uuid4()
    elif case == "missing_completion":
        values["completion_id"] = uuid4()
    elif case == "disabled_policy":
        with transaction(env.auth.engine) as session:
            session.add(
                RetentionPolicyRevision(
                    **policy_values(env.auth, version=2, completed_source_days=None)
                )
            )
        values["policy_version"] = 2
    elif case == "wrong_approved_duration":
        values.update(
            retention_days=29, eligible_after=values["source_ready_at"] + timedelta(days=29)
        )
    elif case == "early_fence":
        values["fenced_at"] -= timedelta(microseconds=1)
    elif case == "invented_deadline":
        values["eligible_after"] -= timedelta(microseconds=1)
    elif case == "negative_counter":
        values["events_removed"] = -1
    elif case == "unfinished_done":
        values.update(state="done", finished_at=values["fenced_at"])
    else:
        values.update(
            state="leased", attempts=1, lease_until=values["fenced_at"] + timedelta(seconds=30)
        )
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.add(RetentionRun(**values))
        session.flush()
    assert error.value.orig.sqlstate == code


def test_same_tenant_completion_cannot_be_attached_to_another_source(source_storage):
    env, source, completion = source_storage
    another = ready(env, simulation_run_id=str(uuid4()))
    assert complete(env, another).status_code == 200
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.add(
            RetentionRun(**run_values(source_storage, source_session_id=UUID(another["id"])))
        )
        session.flush()
    assert error.value.orig.sqlstate == "23503"


def test_valid_expiry_state_is_unique_and_keeps_its_replay_parents(source_storage):
    env, source, completion = source_storage
    values = run_values(source_storage)
    with transaction(env.auth.engine) as session:
        session.add(RetentionRun(**values))
    with transaction(env.auth.engine) as session:
        stored = session.get(RetentionRun, (env.auth.scope.tenant_id, values["id"]))
        assert stored.version == 1
        assert stored.state == "pending" and stored.phase == 0 and stored.events_removed == 0
        assert session.scalar(select(func.count()).select_from(RetentionRun)) == 1
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.add(RetentionRun(**{**values, "id": uuid4()}))
        session.flush()
    assert error.value.orig.sqlstate == "23505"
    for model, identifier in [
        (SourceSession, UUID(source["id"])),
        (SourceCompletion, UUID(completion["id"])),
    ]:
        with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
            session.execute(
                delete(model).where(
                    model.tenant_id == env.auth.scope.tenant_id, model.id == identifier
                )
            )
        assert error.value.orig.sqlstate == "23001"
    with pytest.raises(IntegrityError) as error, transaction(env.auth.engine) as session:
        session.execute(
            delete(RetentionPolicyRevision).where(
                RetentionPolicyRevision.tenant_id == env.auth.scope.tenant_id,
                RetentionPolicyRevision.version == 1,
            )
        )
    assert error.value.orig.sqlstate == "23001"
    assert error.value.orig.diag.constraint_name == "fk_retention_run_policy_duration"


def snapshot(connection, *, historical=False):
    later_tables = {
        "retention_policy_revisions",
        "retention_runs",
        "session_retention_runs",
        "credential_retention_runs",
        "heartbeat_retention_runs",
        "saved_filter_retention_policies",
        "saved_filter_retention_runs",
        "investigation_hold_revisions",
        "saved_filter_expiries",
        "investigation_retirements",
        "positive_evidence_expiries",
        "positive_evidence_expiry_sources",
        "positive_evidence_expiry_cases",
        "positive_evidence_erasure_runs",
        "positive_erasure_chunks",
        "retention_configuration_approvals",
        "audit_anchors",
        "ai_assistance_jobs",
        "baseline_domains",
        "binding_suggestions",
        "device_hardware_binding_revisions",
        "device_hardware_bindings",
        "dns_observations",
        "dns_retention_runs",
        "external_asset_attributes",
        "identity_retention_runs",
        "identity_rule_evaluations",
        "import_batches",
        "login_challenges",
        "mfa_recovery_codes",
        "passive_identity_observations",
        "positive_evidence_expiry_observations",
        "retention_configuration_erasures",
        "sensor_certificates",
        "signal_alert_evidence",
        "signal_alerts",
        "signal_incident_alerts",
        "signal_incidents",
        "tenant_lifecycle_events",
        "tenant_oidc_providers",
        "user_external_identities",
        "user_mfa_factors",
        "retention_identity_approvals",
        "retention_device_erasures",
        "audit_epoch_seals",
        "capture_segment_revisions",
    }
    later_columns = {
        "tenants": {"lifecycle_state", "mfa_required"},
        "sensors": {"dns_enrichment_opt_in", "passive_identity_opt_in", "qnx_lab_tap_opt_in"},
        "workspace_settings": {
            "dns_enrichment_enabled",
            "passive_identity_enabled",
            "qnx_lab_tap_enabled",
        },
        "sensor_credentials": {"proof_erasure_run_id"},
        "sensor_heartbeats": {"diagnostic_erasure_run_id"},
        "baseline_revisions": {"connection_byte_limit", "domain_count", "erasure_id"},
        "mapping_revisions": {"erasure_id"},
        "devices": {"erasure_id"},
        "capture_segments": {
            "description",
            "version",
            "updated_at",
            "archived_at",
            "archive_reason",
        },
        "network_incidents": {"evidence_expiry_id"},
        "network_alerts": {"evidence_expiry_id", "expired_incident_id"},
        "source_sessions": {
            "pcap_sha256",
            "zeek_runtime_digest",
            "tap_packet_count",
            "tap_payload_bytes",
        },
        "investigation_handles": {"signal_id"},
        "manual_incident_alerts": {"signal_id"},
    }
    result = {}
    for table in Base.metadata.sorted_tables:
        if historical and table.name in later_tables:
            continue
        columns = [
            column
            for column in table.c
            if not historical or column.name not in later_columns.get(table.name, set())
        ]
        statement = select(*columns).order_by(*table.primary_key.columns)
        if historical and table.name == "rule_definitions":
            statement = statement.where(
                table.c.rule_id.not_in(["NET-004", "DNS-001", "ID-001", "ID-002"])
            )
        result[table.name] = connection.execute(statement).all()
    return result


def test_empty_rollback_and_prior_upgrade_preserve_old_rows_without_enabling_retention(sensor_env):
    env = sensor_env
    source = ready(env)
    assert complete(env, source).status_code == 200
    with env.auth.engine.begin() as connection:
        before = snapshot(connection)
        historical = snapshot(connection, historical=True)
        command.downgrade(migration_config(connection), "0020_note_formats")
        assert set(inspect(connection).get_table_names()) == {"alembic_version", *historical}
        assert snapshot(connection, historical=True) == historical
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.scalar(select(func.count()).select_from(RetentionPolicyRevision)) == 0
        assert connection.scalar(select(func.count()).select_from(RetentionRun)) == 0
        assert snapshot(connection) == before
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


def test_populated_rollback_refuses_to_remove_approvals_or_replay_expiry_state(source_storage):
    env, source, completion = source_storage
    with transaction(env.auth.engine) as session:
        session.add(RetentionRun(**run_values(source_storage)))
    with pytest.raises(RuntimeError, match="Retention approvals and expiry state"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0020_note_formats")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert connection.scalar(select(func.count()).select_from(RetentionRun)) == 1
        command.check(migration_config(connection))


def test_downgrade_cannot_race_and_discard_a_concurrent_policy_approval(auth_env):
    env = auth_env
    with transaction(env.engine) as writer:
        writer.add(RetentionPolicyRevision(**policy_values(env)))
        writer.flush()
        with pytest.raises(OperationalError) as error:
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), "0020_note_formats")
        assert error.value.orig.sqlstate == "55P03"
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert connection.scalar(select(RetentionPolicyRevision.approved_by)) == env.ids["admin"]
        command.check(migration_config(connection))


def test_stored_retention_duration_remains_exact_across_a_daylight_saving_transition(
    source_storage,
):
    env, source, completion = source_storage
    ready_at = env.auth.clock()
    eligible = ready_at + timedelta(days=150)
    with transaction(env.auth.engine) as session:
        session.add(
            RetentionPolicyRevision(**policy_values(env.auth, version=2, completed_source_days=150))
        )
    values = run_values(
        source_storage,
        policy_version=2,
        retention_days=150,
        eligible_after=eligible,
        fenced_at=eligible,
        available_at=eligible,
    )
    with transaction(env.auth.engine) as session:
        session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
        session.add(RetentionRun(**values))
        session.flush()
        session.expire_all()
        stored = session.get(RetentionRun, (env.auth.scope.tenant_id, values["id"]))
        assert stored.eligible_after.astimezone(UTC) - stored.source_ready_at.astimezone(
            UTC
        ) == timedelta(days=150)
