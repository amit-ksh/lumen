"""Capture segment edit, archive and restore (ADR-0062): revisions, concurrency, refusals."""

from datetime import timedelta
from ipaddress import ip_address
from uuid import UUID

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.inventory.resolver import resolve_static_identity
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.inventory_support import InventoryEnvironment, mapping_body

pytestmark = pytest.mark.postgres

RATIONALE = "Synthetic lifecycle rationale"


def seg_path(env: InventoryEnvironment, suffix: str = "") -> str:
    return f"/api/v1/capture-segments/{env.segment['id']}{suffix}"


def archive(env: InventoryEnvironment, version: int):
    return env.auth.client.post(
        seg_path(env, "/archive"),
        headers=mutation_headers(env.info),
        json={"version": version, "rationale": RATIONALE},
    )


def restore(env: InventoryEnvironment, version: int):
    return env.auth.client.post(
        seg_path(env, "/restore"),
        headers=mutation_headers(env.info),
        json={"version": version, "rationale": RATIONALE},
    )


def test_edit_appends_revisions_and_stale_version_asks_for_review(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    assert env.segment["version"] == 1 and env.segment["archived_at"] is None
    edited = env.auth.client.patch(
        seg_path(env),
        headers=headers,
        json={"version": 1, "name": "<b>Edited</b> segment", "description": "Floor 2 lab"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2 and edited.json()["name"] == "<b>Edited</b> segment"
    stale = env.auth.client.patch(
        seg_path(env), headers=headers, json={"version": 1, "capture_scope": "Stale scope text"}
    )
    assert stale.status_code == 409
    assert "refresh and review" in stale.json()["error"]["message"]
    same = env.auth.client.patch(
        seg_path(env), headers=headers, json={"version": 2, "name": "<b>Edited</b> segment"}
    )
    assert same.status_code == 200 and same.json()["version"] == 2
    scoped = env.auth.client.patch(
        seg_path(env),
        headers=headers,
        json={"version": 2, "capture_scope": "Declared scope 198.51.100.0/24 only"},
    )
    assert scoped.json()["version"] == 3
    history = env.auth.client.get(seg_path(env, "/revisions")).json()
    assert [(row["version"], row["change"]) for row in history["items"]] == [
        (1, "created"),
        (2, "updated"),
        (3, "updated"),
    ]
    first, second, third = history["items"]
    assert first["name"] == env.segment["name"] and first["actor_user_id"] is None
    assert second["name"] == "<b>Edited</b> segment" and second["actor_user_id"] is not None
    assert third["capture_scope"] == "Declared scope 198.51.100.0/24 only"
    assert first["capture_scope"] == env.segment["capture_scope"]
    page = env.auth.client.get(seg_path(env, "/revisions"), params={"limit": 2}).json()
    assert page["next_version"] == 2 and len(page["items"]) == 2
    for body in ({"version": 3}, {"version": 3, "name": None}, {"version": 3, "slug": "x-y"}):
        assert env.auth.client.patch(seg_path(env), headers=headers, json=body).status_code == 422


def test_archive_restore_lifecycle_lists_and_audit(inventory_env: InventoryEnvironment) -> None:
    env = inventory_env
    assert archive(env, 7).status_code == 409
    archived = archive(env, 1)
    assert archived.status_code == 200, archived.text
    body = archived.json()
    assert body["version"] == 2 and body["archived_at"] and body["archive_reason"] == RATIONALE
    assert archive(env, 2).status_code == 409
    assert env.auth.client.get("/api/v1/capture-segments").json()["items"] == []
    shown = env.auth.client.get("/api/v1/capture-segments", params={"include_archived": True})
    assert [row["id"] for row in shown.json()["items"]] == [env.segment["id"]]
    assert env.auth.client.get(seg_path(env)).status_code == 200
    edit = env.auth.client.patch(
        seg_path(env), headers=mutation_headers(env.info), json={"version": 2, "name": "Nope"}
    )
    assert edit.status_code == 409 and edit.json()["error"]["code"] == "segment_archived"
    assert restore(env, 1).status_code == 409
    restored = restore(env, 2)
    assert restored.status_code == 200 and restored.json()["archived_at"] is None
    assert restored.json()["version"] == 3
    assert restore(env, 3).status_code == 409
    assert len(env.auth.client.get("/api/v1/capture-segments").json()["items"]) == 1
    history = env.auth.client.get(seg_path(env, "/revisions")).json()["items"]
    assert [(row["change"], row["archived"]) for row in history] == [
        ("created", False),
        ("archived", True),
        ("restored", False),
    ]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.resource_id == UUID(env.segment["id"]),
                )
                .order_by(AuditEvent.sequence)
            )
        )
    assert actions == ["segment.created", "segment.archived", "segment.restored"]


def test_archived_segment_refuses_new_mappings_sensors_and_keeps_history(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    second = env.auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={"asset_tag": "DEV-PM-02", "name": "Fictional second", "profile": "other"},
    )
    assert second.status_code == 201
    assert archive(env, 1).status_code == 200
    refused = env.auth.client.post(
        "/api/v1/device-mappings",
        headers=headers,
        json=mapping_body(env, device_id=second.json()["id"], address="192.0.2.20"),
    )
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "segment_archived"
    sensor = env.auth.client.post(
        "/api/v1/sensors",
        headers=headers,
        json={
            "slug": "archived-scope",
            "name": "Fictional sensor",
            "capture_segment_id": env.segment["id"],
        },
    )
    assert sensor.status_code == 409 and sensor.json()["error"]["code"] == "segment_archived"
    assert env.auth.client.get("/api/v1/sensors").json()["items"] == []
    # Existing evidence stays readable.
    assert env.auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}").status_code == 200
    assert (
        env.auth.client.get(
            "/api/v1/device-mappings", params={"capture_segment_id": env.segment["id"]}
        ).json()["items"][0]["id"]
        == env.mapping["id"]
    )
    assert restore(env, 2).status_code == 200
    assert (
        env.auth.client.post(
            "/api/v1/device-mappings",
            headers=headers,
            json=mapping_body(env, device_id=second.json()["id"], address="192.0.2.20"),
        ).status_code
        == 201
    )
    assert (
        env.auth.client.post(
            "/api/v1/sensors",
            headers=headers,
            json={
                "slug": "restored-scope",
                "name": "Fictional sensor",
                "capture_segment_id": env.segment["id"],
            },
        ).status_code
        == 201
    )


def test_editing_or_archiving_never_rewrites_historical_attribution(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    observed = env.auth.clock() + timedelta(seconds=5)
    address = ip_address("192.0.2.10")

    def resolved():
        with transaction(env.auth.engine) as session:
            result = resolve_static_identity(
                session, env.auth.scope, UUID(env.segment["id"]), address, observed
            )
            return result.status, result.device_id, result.mapping_revision_id

    before = resolved()
    assert before[0] == "resolved" and before[1] == UUID(env.device["id"])
    headers = mutation_headers(env.info)
    assert (
        env.auth.client.patch(
            seg_path(env),
            headers=headers,
            json={"version": 1, "capture_scope": "Entirely different declared scope text"},
        ).status_code
        == 200
    )
    assert resolved() == before
    assert archive(env, 2).status_code == 200
    assert resolved() == before
    mapping = env.auth.client.get(f"/api/v1/device-mappings/{env.mapping['id']}").json()
    assert mapping["capture_segment_id"] == env.segment["id"]
    revisions = env.auth.client.get(seg_path(env, "/revisions")).json()["items"]
    assert revisions[0]["capture_scope"] == env.segment["capture_scope"]


def test_segment_lifecycle_is_admin_only_and_foreign_tenant_gets_404(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    body = {"version": 1, "name": "Changed"}
    env.auth.client.cookies.clear()
    for role in ("viewer", "analyst"):
        info = signin(env.auth, role)
        headers = mutation_headers(info)
        assert env.auth.client.patch(seg_path(env), headers=headers, json=body).status_code == 403
        assert (
            env.auth.client.post(
                seg_path(env, "/archive"),
                headers=headers,
                json={"version": 1, "rationale": RATIONALE},
            ).status_code
            == 403
        )
        assert env.auth.client.get(seg_path(env, "/revisions")).status_code == 200
        env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    headers = mutation_headers(info)
    assert env.auth.client.patch(seg_path(env), headers=headers, json=body).status_code == 404
    assert env.auth.client.get(seg_path(env, "/revisions")).status_code == 404
    listed = env.auth.client.get("/api/v1/capture-segments", params={"include_archived": True})
    assert listed.json()["items"] == []


def test_revision_table_is_append_only_and_migration_downgrade_refuses_history(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    assert (
        env.auth.client.patch(
            seg_path(env),
            headers=mutation_headers(env.info),
            json={"version": 1, "name": "Edited once"},
        ).status_code
        == 200
    )
    for statement in (
        "UPDATE capture_segment_revisions SET name = name",
        "DELETE FROM capture_segment_revisions",
        "TRUNCATE capture_segment_revisions",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            with transaction(env.auth.engine) as session:
                session.execute(text(statement))
    with pytest.raises(RuntimeError, match="downgrade refused"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0054_audit_anchors")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        connection.exec_driver_sql("ALTER TABLE capture_segment_revisions DISABLE TRIGGER USER")
        connection.exec_driver_sql("DELETE FROM capture_segment_revisions")
        connection.exec_driver_sql("ALTER TABLE capture_segment_revisions ENABLE TRIGGER USER")
        connection.exec_driver_sql("UPDATE capture_segments SET version = 1")
        command.downgrade(migration_config(connection), "0054_audit_anchors")
        assert connection.scalar(text("SELECT to_regclass('capture_segment_revisions')")) is None
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        restored = connection.scalar(text("SELECT to_regclass('capture_segment_revisions')"))
        assert restored is not None
