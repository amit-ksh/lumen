"""Audit epoch seal schema checks in disposable PostgreSQL schemas."""

from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.epoch_models import AuditEpochSeal
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    AUDIT_EPOCH_SEAL_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
)
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.retention.models import RetentionPolicyRevision
from sqlalchemy import inspect, literal_column, select, text, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin

pytestmark = pytest.mark.postgres
REVISION = "0044_audit_epoch_seal"
PREVIOUS = "0043_device_erasure"
TABLE = "audit_epoch_seals"


def test_audit_epoch_seal_empty_rollback_preserves_legacy_rows(auth_env):
    policy = auth_env.client.patch(
        "/api/v1/retention-policy",
        headers=mutation_headers(signin(auth_env)),
        json={
            "version": 0,
            "completed_source_days": 30,
            "archived_device_days": 90,
            "rationale": "Preserve the synthetic policy through the audit seal migration.",
        },
    )
    assert policy.status_code == 200 and policy.json()["version"] == 1
    with auth_env.engine.begin() as connection:
        command.check(migration_config(connection))
        command.downgrade(migration_config(connection), REVISION)
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
        assert inspect(connection).has_table(TABLE)
        # Later revisions add columns to these tables; compare the columns that exist at
        # this revision so the rollback is checked against what 0044 itself wrote.
        present = {
            table.name: [c for c in table.c if c.name in _columns(connection, table.name)]
            for table in (
                AuditEvent.__table__,
                AuditHead.__table__,
                RetentionPolicyRevision.__table__,
            )
        }
        queries = (
            select(*present["audit_events"]).order_by(AuditEvent.tenant_id, AuditEvent.sequence),
            select(*present["audit_heads"]).order_by(AuditHead.tenant_id),
            select(*present["retention_policy_revisions"]).order_by(
                RetentionPolicyRevision.tenant_id, RetentionPolicyRevision.version
            ),
        )
        original = [connection.execute(query).all() for query in queries]

        command.downgrade(migration_config(connection), PREVIOUS)
        assert not inspect(connection).has_table(TABLE)
        assert [connection.execute(query).all() for query in queries] == original

        command.upgrade(migration_config(connection), MIGRATION_HEAD)
        assert inspect(connection).has_table(TABLE)
        assert [connection.execute(query).all() for query in queries] == original


def _columns(connection, table):
    return {column["name"] for column in inspect(connection).get_columns(table)}


def _append_seal_audit(session, env):
    operation = uuid4()
    actor = env.ids["admin"]
    audit = append_audit(
        session,
        env.scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=AUDIT_EPOCH_SEAL_ACTION,
        resource_type=AUDIT_EPOCH_SEAL_RESOURCE,
        resource_id=operation,
        request_id=uuid4(),
        metadata=AuditMetadata(
            reason_code="retention_approved",
            audit_epoch_seal_sha256="a" * 64,
        ),
    )
    return audit


def _make_receipt(audit, **overrides):
    return AuditEpochSeal(
        **(
            {
                "tenant_id": audit.tenant_id,
                "id": audit.resource_id,
                "actor_id": audit.user_actor_id,
                "audit_id": audit.id,
                "retention_days": 30,
                "max_entries": 10_000,
                "through_sequence": audit.sequence - 1,
                "head_sequence": audit.sequence - 1,
                "checked_at": audit.occurred_at + timedelta(days=31),
                "cutoff": audit.occurred_at + timedelta(days=1),
                "latest_occurred_at": audit.occurred_at,
                "through_hash": audit.previous_hash,
                "head_hash": audit.previous_hash,
                "dependency_sha256": "b" * 64,
                "plan_sha256": "c" * 64,
            }
            | overrides
        )
    )


def test_audit_epoch_seal_checks_shape_and_exact_audit_binding(auth_env):
    with transaction(auth_env.engine) as session:
        audit = _append_seal_audit(session, auth_env)
        cases = (
            ({"format_version": 2}, "ck_audit_epoch_seals_version"),
            ({"retention_days": 0}, "ck_audit_epoch_seals_bounds"),
            ({"max_entries": 1}, "ck_audit_epoch_seals_bounds"),
            ({"through_sequence": 0}, "ck_audit_epoch_seals_bounds"),
            ({"through_sequence": audit.sequence}, "ck_audit_epoch_seals_bounds"),
            ({"head_sequence": 10_000}, "ck_audit_epoch_seals_bounds"),
            (
                {"latest_occurred_at": audit.occurred_at + timedelta(days=2)},
                "ck_audit_epoch_seals_clocks",
            ),
            ({"cutoff": audit.occurred_at + timedelta(days=31)}, "ck_audit_epoch_seals_clocks"),
            ({"dependency_sha256": "A" * 64}, "ck_audit_epoch_seals_digests"),
            ({"audit_action": "user.updated"}, "ck_audit_epoch_seals_vocabulary"),
            ({"tenant_id": auth_env.foreign_scope.tenant_id}, "fk_audit_epoch_seal_audit"),
            ({"actor_id": auth_env.ids["analyst"]}, "fk_audit_epoch_seal_audit"),
            ({"id": uuid4()}, "fk_audit_epoch_seal_audit"),
        )
        for overrides, constraint in cases:
            with pytest.raises(IntegrityError) as error, session.begin_nested():
                session.add(_make_receipt(audit, **overrides))
                session.flush()
            assert error.value.orig.diag.constraint_name == constraint

        receipt = _make_receipt(audit)
        session.add(receipt)
        session.flush()
        assert receipt.format_version == 1 and receipt.audit_id == audit.id
        with pytest.raises(IntegrityError) as error, session.begin_nested():
            session.execute(
                update(AuditEpochSeal)
                .where(AuditEpochSeal.tenant_id == audit.tenant_id, AuditEpochSeal.id == receipt.id)
                .values(checked_at=literal_column("'infinity'::timestamptz"))
            )
        assert error.value.orig.diag.constraint_name == "ck_audit_epoch_seals_clocks"
        with pytest.raises(IntegrityError) as error, session.begin_nested():
            duplicate = _append_seal_audit(session, auth_env)
            session.add(_make_receipt(duplicate))
            session.flush()
        assert error.value.orig.diag.constraint_name == "uq_audit_epoch_seal_tenant"


@pytest.mark.parametrize("marker", ["receipt", "action", "resource"])
def test_audit_epoch_seal_downgrade_refuses_durable_history(auth_env, marker):
    with transaction(auth_env.engine) as session:
        audit = _append_seal_audit(session, auth_env)
        if marker == "receipt":
            session.add(_make_receipt(audit))
        elif marker == "action":
            audit.resource_type = "user"
        else:
            audit.action = "user.updated"

    with auth_env.engine.begin() as connection:
        command.downgrade(migration_config(connection), REVISION)
    with pytest.raises(RuntimeError, match="Audit epoch seal history requires a recovery decision"):
        with auth_env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with auth_env.engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
        assert inspect(connection).has_table(TABLE)
        assert (
            connection.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == audit.tenant_id, AuditEvent.id == audit.id
                )
            )
            == audit.id
        )
