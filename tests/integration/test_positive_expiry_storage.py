"""Retain exact positive-evidence approval scope across the PostgreSQL schema lifecycle."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
    hash_entry,
    verify_chain,
)
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.investigations.models import InvestigationRetirement
from mediguard_api.retention import recovery
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryCase,
    PositiveEvidenceExpirySource,
    RetentionPolicyRevision,
)
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_api.sources.models import SourceCompletion
from mediguard_contracts.fixture_catalog import reviewed_input
from sqlalchemy import delete, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from tests.conftest import migration_config
from tests.integration.auth_support import signin
from tests.integration.test_failure_windows import accept, records
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path as review_path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres

PREVIOUS = "0033_positive_evidence_policy"
TABLES = {
    "positive_evidence_expiries",
    "positive_evidence_expiry_sources",
    "positive_evidence_expiry_cases",
}


def test_upgrade_and_empty_rollback_preserve_recorded_retention(timing_case):
    env, _, _ = timing_case
    with env.engine.begin() as connection:
        # Compare only the columns that exist at PREVIOUS; later migrations add period columns
        # (all NULL here: their downgrades refuse to drop recorded values).
        policy = text(
            "SELECT to_jsonb(p) - ARRAY['configuration_revision_days', 'archived_device_days', "
            "'completed_source_identity_days', 'dns_observation_days', 'passive_identity_days', "
            "'external_import_days'] FROM retention_policy_revisions p ORDER BY tenant_id, version"
        )
        history = text(
            "SELECT * FROM investigation_retirements ORDER BY tenant_id, kind, incident_id"
        )
        before = (connection.execute(policy).all(), connection.execute(history).all())
        assert before[0] and before[1]
        assert TABLES.issubset(inspect(connection).get_table_names())
        command.downgrade(migration_config(connection), PREVIOUS)
        assert not TABLES.intersection(inspect(connection).get_table_names())
        assert (connection.execute(policy).all(), connection.execute(history).all()) == before

        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert TABLES.issubset(inspect(connection).get_table_names())
        assert (connection.execute(policy).all(), connection.execute(history).all()) == before
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD


@pytest.fixture
def approval_scope(timing_case):
    env, source, _ = timing_case
    review = fetch(env.client, review_path(source))
    deadline = datetime.fromisoformat(review["timing"]["eligible_at"])
    env.clock.now = deadline
    signin(env)
    review = fetch(env.client, review_path(source))
    timing = review["timing"]
    assert timing["status"] == "age_reached"
    tenant, source_id = env.scope.tenant_id, UUID(source["id"])
    with transaction(env.engine) as session:
        completion = session.scalar(
            select(SourceCompletion.id).where(
                SourceCompletion.tenant_id == tenant,
                SourceCompletion.source_session_id == source_id,
            )
        )
        retired = session.scalar(
            select(InvestigationRetirement.incident_id).where(
                InvestigationRetirement.tenant_id == tenant,
                InvestigationRetirement.kind == "network",
            )
        )
        assert completion is not None and retired is not None
    values = {
        "tenant_id": tenant,
        "id": uuid4(),
        "review_source_id": source_id,
        "policy_version": timing["policy_version"],
        "retention_days": timing["retention_days"],
        "approved_by": env.ids["admin"],
        "component_sha256": timing["component_sha256"],
        "age_basis_at": datetime.fromisoformat(timing["age_basis_at"]),
        "eligible_at": deadline,
        "approved_at": deadline,
        "source_count": review["source_count"],
        "case_count": review["network_investigation_count"],
        "alert_count": review["alert_count"],
    }
    return env, values, completion, retired


def approval_audit(session, env, operation, **changes):
    # Seed the same append-only chain shape the future approval transaction must use.
    lock_tenant(session, env.scope, write=True)
    head = session.get(AuditHead, env.scope.tenant_id)
    assert head is not None
    values = {
        "id": uuid4(),
        "tenant_id": env.scope.tenant_id,
        "sequence": head.last_sequence + 1,
        "encoding_version": 1,
        "actor_type": "user",
        "user_actor_id": env.ids["admin"],
        "action": POSITIVE_EXPIRY_ACTION,
        "resource_type": POSITIVE_EXPIRY_RESOURCE,
        "resource_id": operation,
        "occurred_at": env.clock(),
        "request_id": uuid4(),
        "details": {
            "outcome": "success",
            "reason_code": "retention_approved",
            "fields_changed": [],
        },
        "previous_hash": head.last_hash,
    }
    row = AuditEvent(**(values | changes))
    row.entry_hash = hash_entry(row)
    session.add(row)
    head.last_sequence, head.last_hash = row.sequence, row.entry_hash
    session.flush()
    return row.id


def source_member(values, completion, **changes):
    return PositiveEvidenceExpirySource(
        **(
            {
                "tenant_id": values["tenant_id"],
                "source_session_id": values["review_source_id"],
                "expiry_id": values["id"],
                "completion_id": completion,
            }
            | changes
        )
    )


def case_member(values, incident, **changes):
    return PositiveEvidenceExpiryCase(
        **(
            {"tenant_id": values["tenant_id"], "expiry_id": values["id"], "incident_id": incident}
            | changes
        )
    )


def rejects(session, row, code, constraint=None):
    with pytest.raises(IntegrityError) as error, session.begin_nested():
        session.add(row)
        session.flush()
    assert error.value.orig.sqlstate == code
    if constraint is not None:
        assert error.value.orig.diag.constraint_name == constraint


def test_approval_references_exact_actor_policy_audit_and_utc_deadline(approval_scope):
    env, values, completion, retired = approval_scope
    with transaction(env.engine) as session:
        audit = approval_audit(session, env, values["id"])
        base = values | {"audit_id": audit}
        baseline = session.get(RetentionPolicyRevision, (env.scope.tenant_id, 1))
        assert baseline is not None and baseline.positive_evidence_days is None
        for changes, sqlstate, constraint in (
            ({"policy_version": 1}, "23503", "fk_positive_expiry_policy"),
            (
                {
                    "retention_days": 2,
                    "eligible_at": values["eligible_at"] + timedelta(days=1),
                    "approved_at": values["approved_at"] + timedelta(days=1),
                },
                "23503",
                "fk_positive_expiry_policy",
            ),
            ({"approved_by": env.ids["foreign"]}, "23503", None),
            ({"approved_by": env.ids["analyst"]}, "23503", "fk_positive_expiry_audit"),
            ({"id": uuid4()}, "23503", "fk_positive_expiry_audit"),
            ({"audit_id": uuid4()}, "23503", "fk_positive_expiry_audit"),
            ({"audit_action": "retention.started"}, "23514", None),
            ({"component_sha256": "x" * 64}, "23514", None),
            ({"case_count": values["alert_count"] + 1}, "23514", None),
            ({"source_count": 0}, "23514", None),
            ({"approved_at": text("'infinity'::timestamptz")}, "23514", None),
            ({"eligible_at": values["eligible_at"] - timedelta(microseconds=1)}, "23514", None),
            ({"approved_at": values["approved_at"] - timedelta(microseconds=1)}, "23514", None),
        ):
            rejects(session, PositiveEvidenceExpiry(**(base | changes)), sqlstate, constraint)

        session.add(PositiveEvidenceExpiry(**base))
        session.flush()
        session.add_all([source_member(values, completion), case_member(values, retired)])

    with transaction(env.engine) as session:
        receipt = session.get(PositiveEvidenceExpiry, (env.scope.tenant_id, values["id"]))
        assert receipt is not None and receipt.audit_id == audit
        assert receipt.approved_at == receipt.eligible_at == values["eligible_at"]
        assert verify_chain(session, env.scope).valid
        assert (
            session.get(
                PositiveEvidenceExpirySource, (env.scope.tenant_id, values["review_source_id"])
            ).completion_id
            == completion
        )
        assert (
            session.get(PositiveEvidenceExpiryCase, (env.scope.tenant_id, retired)).kind
            == "network"
        )
        with pytest.raises(IntegrityError) as blocked, session.begin_nested():
            session.execute(
                delete(AuditEvent).where(
                    AuditEvent.tenant_id == env.scope.tenant_id, AuditEvent.id == audit
                )
            )
        assert blocked.value.orig.diag.constraint_name == "fk_positive_expiry_audit"


def test_source_and_retired_case_scope_cannot_be_swapped_or_approved_twice(
    approval_scope, sensor_env
):
    env, values, completion, retired = approval_scope
    descriptor, _ = reviewed_input("metadata-v1-failures")
    response = register(
        sensor_env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
        simulation_run_id=str(uuid4()),
    )
    assert response.status_code == 200, response.text
    second = response.json()["source"]
    accept(sensor_env, second, records("failures"))
    completed = complete(sensor_env, second)
    assert completed.status_code == 200, completed.text
    second_id, second_completion = UUID(second["id"]), UUID(completed.json()["id"])

    with pytest.raises(IntegrityError) as missing_source, transaction(env.engine) as session:
        # A valid completion for another member does not satisfy the reviewed-source reference.
        audit = approval_audit(session, env, values["id"])
        session.add(PositiveEvidenceExpiry(**values, audit_id=audit))
        session.flush()
        session.add(source_member(values, second_completion, source_session_id=second_id))
    assert missing_source.value.orig.diag.constraint_name == "fk_positive_expiry_review_source"

    with transaction(env.engine) as session:
        audit = approval_audit(session, env, values["id"])
        session.add(PositiveEvidenceExpiry(**values, audit_id=audit))
        session.flush()
        for row, name, code in (
            (
                source_member(values, second_completion),
                "fk_positive_expiry_source_completion",
                "23503",
            ),
            (
                source_member(values, completion, expiry_id=uuid4()),
                "fk_positive_expiry_source_operation",
                "23503",
            ),
            (source_member(values, completion, tenant_id=uuid4()), None, "23503"),
            (case_member(values, uuid4()), "fk_positive_expiry_case_retirement", "23503"),
            (
                case_member(values, retired, expiry_id=uuid4()),
                "fk_positive_expiry_case_operation",
                "23503",
            ),
            (case_member(values, retired, kind="manual"), None, "23514"),
        ):
            rejects(session, row, code, name)
        session.add_all([source_member(values, completion), case_member(values, retired)])
        session.flush()

        with session.begin_nested() as attempted:
            other = values | {"id": uuid4(), "review_source_id": second_id}
            other_audit = approval_audit(session, env, other["id"])
            session.add(PositiveEvidenceExpiry(**other, audit_id=other_audit))
            session.flush()
            session.add(source_member(other, second_completion))
            session.flush()
            rejects(
                session,
                source_member(other, completion, source_session_id=values["review_source_id"]),
                "23505",
                "pk_positive_evidence_expiry_sources",
            )
            rejects(
                session, case_member(other, retired), "23505", "pk_positive_evidence_expiry_cases"
            )
            attempted.rollback()


@pytest.mark.parametrize("history", ["stored", "audit_only", "wrong_action", "wrong_resource"])
def test_rollback_and_existing_recovery_refuse_uncovered_expiry_history(approval_scope, history):
    env, values, completion, retired = approval_scope
    with recovery.snapshot(env.engine) as before:
        portable = recovery.capture_record(before)
        assert portable.version == 9
        with transaction(env.engine) as session:
            changes = (
                {"action": "retention.started"}
                if history == "wrong_action"
                else {"resource_type": "retention_run"}
                if history == "wrong_resource"
                else {}
            )
            audit = approval_audit(session, env, values["id"], **changes)
            if history == "stored":
                session.add(PositiveEvidenceExpiry(**values, audit_id=audit))
                session.flush()
                session.add_all([source_member(values, completion), case_member(values, retired)])
        with recovery.snapshot(env.engine) as after:
            for check, code in (
                (lambda: recovery.capture_record(after), "positive_evidence_expiry_mismatch"),
                (lambda: recovery.check_record(portable, after), "audit_lineage_mismatch"),
                (
                    lambda: recovery.check_coverage(after, before),
                    "positive_evidence_expiry_mismatch",
                ),
                (lambda: recovery.check_coverage(before, after), "audit_lineage_mismatch"),
            ):
                with pytest.raises(RecoveryBlocked, match=code):
                    check()

    with pytest.raises(RuntimeError, match="Positive evidence expiry history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert TABLES.issubset(inspect(connection).get_table_names())


def test_rollback_does_not_race_an_in_flight_expiry_approval(approval_scope):
    env, values, completion, retired = approval_scope
    with transaction(env.engine) as writer:
        audit = approval_audit(writer, env, values["id"])
        writer.add(PositiveEvidenceExpiry(**values, audit_id=audit))
        writer.flush()
        writer.add_all([source_member(values, completion), case_member(values, retired)])
        writer.flush()
        with pytest.raises(OperationalError) as busy:
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), PREVIOUS)
        assert busy.value.orig.sqlstate == "55P03"

    with pytest.raises(RuntimeError, match="Positive evidence expiry history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
