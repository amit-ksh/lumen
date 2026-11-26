"""Qualify retained device storage and its API on owned PostgreSQL schemas."""

from datetime import datetime, timedelta
from ipaddress import ip_address
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.db import MIGRATION_HEAD, Base, transaction
from mediguard_api.inventory.models import Device
from mediguard_api.inventory.resolver import resolve_static_identity
from mediguard_api.retention import identity_binding, recovery
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.recovery_record import RecoveryBlocked
from sqlalchemy import false, inspect, literal, select, text, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_approval_recovery import _device_ready
from tests.integration.test_identity_erasure_plan import _approve
from tests.integration.test_identity_retention_approval import RECEIPTS
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch

pytestmark = pytest.mark.postgres
PREVIOUS = "0042_identity_retention_approval"
DEVICES = "/api/v1/devices"
ACTION = "retention.device_content_erased"
RESOURCE = "device_identity_erasure"
REMOVED_FIELDS = ("asset_tag", "name", "profile", "description", "archive_reason")
RETAINED_FIELDS = ("id", "tenant_id", "version", "created_at", "updated_at", "archived_at")


@pytest.fixture
def approved_inventory(inventory_env):
    # Give the static mapping a real historical interval before archive.
    inventory_env.auth.clock.now += timedelta(seconds=1)
    env, _, headers = _device_ready(inventory_env)
    return inventory_env, headers, _approve(env, headers, "device", inventory_env.device["id"])


def _preview_path(approval):
    return f"{RECEIPTS}/{approval['id']}/erasure"


def _projected_binding(connection, receipt):
    """Read the exact v1 row commitment using the current physical schema."""
    connection.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
    tenant, device = UUID(receipt["tenant_id"]), UUID(receipt["identity_id"])
    rows = connection.scalar(select(identity_binding.device_rows(tenant, device)))
    return identity_binding.review_binding(
        rows,
        tenant,
        "device",
        device,
        "archived",
        {
            "policy_version": receipt["policy_version"],
            "retention_days": receipt["retention_days"],
            "age_basis_at": datetime.fromisoformat(receipt["age_basis_at"]),
            "review_after": datetime.fromisoformat(receipt["review_after"]),
        },
    ).review_sha256


def test_device_erasure_round_trip_keeps_legacy_approval(approved_inventory, monkeypatch):
    fixture, _, receipt = approved_inventory
    env = fixture.auth
    path = f"{DEVICES}/{receipt['identity_id']}"
    original = fetch(env.client, path)
    preview = fetch(env.client, _preview_path(receipt))
    with recovery.snapshot(env.engine) as snapshot:
        before = recovery.capture_record(snapshot)
        assert before.version == 14
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        command.downgrade(migration_config(connection), PREVIOUS)
        assert not inspect(connection).has_table("retention_device_erasures")
        assert "erasure_id" not in {
            column["name"] for column in inspect(connection).get_columns("devices")
        }
        row_commitment = identity_binding._rows

        absent = {
            name
            for name in (table.name for table in Base.metadata.sorted_tables)
            if not inspect(connection).has_table(name)
        }

        def legacy_full_row(table, tenant, condition, **kwargs):
            if table.name in absent:
                # Tables created by later revisions held no rows at the legacy revision.
                return select(literal("").label("token")).where(false())
            return row_commitment(table, tenant, condition)

        with monkeypatch.context() as legacy:
            legacy.setattr(identity_binding, "_rows", legacy_full_row)
            original_v1 = _projected_binding(connection, receipt)
        assert original_v1 == receipt["review_sha256"]
        command.upgrade(migration_config(connection), MIGRATION_HEAD)
        assert _projected_binding(connection, receipt) == original_v1
        command.check(migration_config(connection))
    assert fetch(env.client, path) == original
    assert fetch(env.client, _preview_path(receipt)) == preview
    assert fetch(env.client, f"{RECEIPTS}/{receipt['id']}") == receipt
    with recovery.snapshot(env.engine) as snapshot:
        assert recovery.capture_record(snapshot) == before


def _stage_erasure(session, env, approval, original, plan, *, mode="complete", approval_id=None):
    """Model a future scrub in the disposable schema using its bound receipt and header."""
    tenant, device = env.scope.tenant_id, UUID(approval["identity_id"])
    operation = uuid4()
    actor = env.ids["admin"]
    if mode != "marker_only":
        device_digest = configuration_fingerprint(original)
        audit = append_audit(
            session,
            env.scope,
            actor=AuditActor(actor_type="user", user_id=actor),
            action=ACTION,
            resource_type=RESOURCE,
            resource_id=operation,
            request_id=uuid4(),
            metadata=AuditMetadata(
                reason_code="retention_approved",
                device_erasure_sha256=configuration_fingerprint(
                    (plan["plan_sha256"], device_digest)
                ),
            ),
        )
        session.execute(
            text("""
                INSERT INTO retention_device_erasures (
                    tenant_id, id, approval_id, device_id, actor_id, audit_id,
                    erased_at, plan_sha256, device_sha256
                ) VALUES (
                    :tenant, :operation, :approval, :device, :actor, :audit,
                    :erased_at, :plan_sha256, :device_sha256
                )
                """),
            {
                "tenant": tenant,
                "operation": operation,
                "approval": approval_id or UUID(approval["id"]),
                "device": device,
                "actor": actor,
                "audit": audit.id,
                "erased_at": env.clock(),
                "plan_sha256": plan["plan_sha256"],
                "device_sha256": device_digest,
            },
        )
    if mode != "receipt_only":
        cleared = dict.fromkeys(REMOVED_FIELDS)
        if mode == "retained_content":
            del cleared["description"]
        if mode == "missing_archive_clock":
            cleared["archived_at"] = None
        session.execute(
            update(Device)
            .where(Device.tenant_id == tenant, Device.id == device)
            .values(**cleared, erasure_id=operation)
        )
    return operation


@pytest.mark.parametrize(
    ("mode", "sqlstate", "constraint"),
    [
        ("receipt_only", "23503", "fk_device_erasure_header"),
        ("marker_only", "23503", "fk_devices_erasure_receipt"),
        ("retained_content", "23514", "ck_devices_erasure_shape"),
        ("missing_archive_clock", "23514", "ck_devices_erasure_shape"),
    ],
)
def test_erased_header_and_typed_receipt_are_atomic(approved_inventory, mode, sqlstate, constraint):
    fixture, _, approval = approved_inventory
    env = fixture.auth
    path = f"{DEVICES}/{approval['identity_id']}"
    original = fetch(env.client, path)
    plan = fetch(env.client, _preview_path(approval))
    with pytest.raises(IntegrityError) as error, transaction(env.engine) as session:
        _stage_erasure(session, env, approval, original, plan, mode=mode)
    assert error.value.orig.sqlstate == sqlstate
    assert error.value.orig.diag.constraint_name == constraint
    assert fetch(env.client, path) == original
    assert fetch(env.client, _preview_path(approval)) == plan
    with env.engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT count(*) FROM retention_device_erasures WHERE tenant_id = :tenant"),
                {"tenant": env.scope.tenant_id},
            )
            == 0
        )
        assert (
            connection.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == ACTION,
                )
            )
            is None
        )


def _create_device(env, headers, *, tag):
    response = env.client.post(
        DEVICES,
        headers=headers,
        json={
            "asset_tag": tag,
            "name": "Fictional other device",
            "profile": "patient_monitor",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_receipt_cannot_use_approval_for_another_owned_device(approved_inventory):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    other = _create_device(env, headers, tag="ERASURE-DIFFERENT-ROOT")
    archived = env.client.post(
        f"{DEVICES}/{other['id']}/archive",
        headers=headers,
        json={"version": other["version"], "rationale": "Retire the other fictional device"},
    )
    assert archived.status_code == 200
    env.clock.now += timedelta(days=1)
    headers = mutation_headers(signin(env))
    other_approval = _approve(env, headers, "device", other["id"])
    path = f"{DEVICES}/{approval['identity_id']}"
    original = fetch(env.client, path)
    plan = fetch(env.client, _preview_path(approval))
    with pytest.raises(IntegrityError) as error, transaction(env.engine) as session:
        _stage_erasure(
            session, env, approval, original, plan, approval_id=UUID(other_approval["id"])
        )
    assert error.value.orig.sqlstate == "23503"
    assert error.value.orig.diag.constraint_name == "fk_device_erasure_approval"
    assert fetch(env.client, path) == original


def test_erased_device_reads_preserve_only_owned_history(approved_inventory):
    fixture, headers, approval = approved_inventory
    env, identity = fixture.auth, approval["identity_id"]
    path = f"{DEVICES}/{identity}"
    original = fetch(env.client, path)
    plan = fetch(env.client, _preview_path(approval))
    other = _create_device(env, headers, tag="ERASURE-UNCHANGED-NEIGHBOR")
    archived_at = datetime.fromisoformat(original["archived_at"])
    at_mapping = datetime.fromisoformat(fixture.revision["effective_from"])
    segment = UUID(fixture.segment["id"])
    address = ip_address(fixture.revision["address"])
    revision_path = f"/api/v1/device-mappings/{fixture.mapping['id']}/revisions"
    original_history = fetch(env.client, revision_path)
    with recovery.snapshot(env.engine) as original_copy:
        trusted = recovery.capture_record(original_copy)
    with transaction(env.engine) as session:
        resolved = resolve_static_identity(session, env.scope, segment, address, at_mapping)
        assert (resolved.status, resolved.device_id) == ("resolved", UUID(identity))
        operation = _stage_erasure(session, env, approval, original, plan)

    header = {field: original[field] for field in RETAINED_FIELDS}
    header.update(erasure_id=str(operation), state="erased")
    assert fetch(env.client, path) == header
    assert fetch(env.client, DEVICES)["items"] == [other]
    admin_page = fetch(env.client, DEVICES, include_archived=True)
    assert {entry["id"]: entry for entry in admin_page["items"]} == {
        identity: header,
        other["id"]: other,
    }
    assert fetch(env.client, revision_path) == original_history
    with transaction(env.engine) as session:
        assert resolve_static_identity(session, env.scope, segment, address, at_mapping) == resolved
        assert (
            resolve_static_identity(session, env.scope, segment, address, archived_at).status
            == "unknown"
        )

    review = fetch(env.client, f"{PATH}/device/{identity}")
    assert review["state"] == "erased"
    assert review["binding"] == {"status": "erased", "review_sha256": None}
    assert review["approval"]["matching_id"] is None
    assert fetch(env.client, f"{RECEIPTS}/{approval['id']}") == approval
    assert env.client.get(_preview_path(approval)).status_code == 409
    assert (
        env.client.patch(
            path,
            headers=headers,
            json={"version": header["version"], "name": "Fictional replacement"},
        ).status_code
        == 409
    )

    with recovery.snapshot(env.engine) as erased_copy:
        with pytest.raises(RecoveryBlocked, match="^device_erasure_mismatch$"):
            recovery.capture_record(erased_copy)
        with pytest.raises(RecoveryBlocked, match="^audit_lineage_mismatch$"):
            recovery.check_record(trusted, erased_copy)
        with pytest.raises(RecoveryBlocked, match="^device_erasure_mismatch$"):
            recovery.check_coverage(erased_copy, erased_copy)
    with pytest.raises(RuntimeError, match="Erased device history requires a recovery decision"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    assert fetch(env.client, path) == header

    for role in ("viewer", "analyst"):
        signin(env, role)
        masked = {**header, "erasure_id": None}
        assert fetch(env.client, path) == masked
        visible = fetch(env.client, DEVICES, include_archived=True)
        assert {item["id"]: item for item in visible["items"]}[identity] == masked
        assert env.client.get(f"{PATH}/device/{identity}").status_code == 403
    signin(env, "foreign", tenant="lab-b")
    assert env.client.get(path).status_code == 404
    assert fetch(env.client, DEVICES, include_archived=True)["items"] == []
    env.client.cookies.clear()
    assert env.client.get(path).status_code == 401
