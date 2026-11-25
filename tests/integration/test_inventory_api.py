from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.inventory.models import CaptureSegment, Device, DeviceMapping, MappingRevision
from sqlalchemy import event, func, select

from tests.integration.auth_support import COOKIE, ORIGIN, mutation_headers, signin
from tests.integration.inventory_support import InventoryEnvironment, mapping_body, publication

pytestmark = pytest.mark.postgres


def operations(env: InventoryEnvironment) -> list[tuple[str, str, dict | None]]:
    device = f"/api/v1/devices/{env.device['id']}"
    mapping = f"/api/v1/device-mappings/{env.mapping['id']}"
    return [
        ("GET", "/api/v1/devices", None),
        ("GET", device, None),
        ("GET", "/api/v1/capture-segments", None),
        ("GET", f"/api/v1/capture-segments/{env.segment['id']}", None),
        ("GET", "/api/v1/device-mappings", None),
        ("GET", mapping, None),
        ("GET", mapping + "/revisions", None),
        (
            "POST",
            "/api/v1/devices",
            {"asset_tag": "NEW-01", "name": "Fictional", "profile": "other"},
        ),
        (
            "POST",
            "/api/v1/capture-segments",
            {"slug": "new-lab", "name": "Fictional", "capture_scope": "Synthetic fixtures only"},
        ),
        ("POST", "/api/v1/device-mappings", mapping_body(env)),
        ("PATCH", device, {"version": 1, "name": "Fictional changed"}),
        (
            "POST",
            mapping + "/revisions",
            publication(env, effective_from=(env.auth.clock() + timedelta(seconds=1)).isoformat()),
        ),
        ("POST", device + "/archive", {"version": 1, "rationale": "Synthetic inventory archive"}),
        ("GET", f"/api/v1/capture-segments/{env.segment['id']}/revisions", None),
        ("PATCH", f"/api/v1/capture-segments/{env.segment['id']}", {"version": 1, "name": "Edit"}),
        (
            "POST",
            f"/api/v1/capture-segments/{env.segment['id']}/archive",
            {"version": 1, "rationale": "Synthetic segment archive"},
        ),
        (
            "POST",
            f"/api/v1/capture-segments/{env.segment['id']}/restore",
            {"version": 1, "rationale": "Synthetic segment restore"},
        ),
    ]


def test_missing_auth_denies_every_inventory_endpoint(inventory_env: InventoryEnvironment) -> None:
    env = inventory_env
    env.auth.client.cookies.clear()
    for method, path, payload in operations(env):
        response = env.auth.client.request(method, path, json=payload, headers={"Origin": ORIGIN})
        assert response.status_code == 401, (method, path, response.text)


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_each_role_reads_inventory_and_only_admin_writes(
    inventory_env: InventoryEnvironment,
    role: str,
) -> None:
    env = inventory_env
    env.auth.client.cookies.clear()
    info = signin(env.auth, role)
    for method, path, payload in operations(env):
        if method != "GET" and role == "admin":
            continue  # Normal admin mutation behavior is tested below with fresh versions.
        response = env.auth.client.request(
            method, path, json=payload, headers=mutation_headers(info)
        )
        assert response.status_code == (200 if method == "GET" else 403), (
            method,
            path,
            response.text,
        )


@pytest.mark.parametrize("missing", ["csrf", "origin"])
def test_every_inventory_mutation_requires_origin_and_csrf(
    inventory_env: InventoryEnvironment,
    missing: str,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    del headers["Origin" if missing == "origin" else "X-CSRF-Token"]
    for method, path, payload in operations(env):
        if method != "GET":
            assert (
                env.auth.client.request(method, path, json=payload, headers=headers).status_code
                == 403
            )


def test_normal_device_edit_archive_and_history_audited(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    path = f"/api/v1/devices/{env.device['id']}"
    headers = mutation_headers(env.info)
    response = env.auth.client.patch(
        path, headers=headers, json={"version": 1, "name": "<untrusted> fictional name"}
    )
    assert response.status_code == 200 and response.json()["version"] == 2
    assert response.json()["name"] == "<untrusted> fictional name"
    assert (
        env.auth.client.patch(
            path, headers=headers, json={"version": 1, "profile": "other"}
        ).status_code
        == 409
    )
    archived = env.auth.client.post(
        path + "/archive",
        headers=headers,
        json={"version": 2, "rationale": "Synthetic inventory archive"},
    )
    assert archived.status_code == 200 and archived.json()["version"] == 3
    assert archived.json()["archived_at"] is not None
    assert env.auth.client.get("/api/v1/devices").json()["items"] == []
    assert (
        len(
            env.auth.client.get("/api/v1/devices", params={"include_archived": True}).json()[
                "items"
            ]
        )
        == 1
    )
    assert env.auth.client.get(path).status_code == 200
    assert (
        env.auth.client.patch(
            path, headers=headers, json={"version": 3, "name": "Changed"}
        ).status_code
        == 409
    )
    assert (
        env.auth.client.post(
            "/api/v1/device-mappings", headers=headers, json=mapping_body(env)
        ).status_code
        == 409
    )
    assert (
        env.auth.client.post(
            f"/api/v1/device-mappings/{env.mapping['id']}/revisions",
            headers=headers,
            json=publication(
                env, effective_from=(env.auth.clock() + timedelta(seconds=1)).isoformat()
            ),
        ).status_code
        == 409
    )
    assert env.auth.client.delete(path, headers=headers).status_code == 405
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.resource_id == UUID(env.device["id"]),
                )
                .order_by(AuditEvent.sequence)
            )
        )
        assert actions == ["device.created", "device.updated", "device.archived"]


def test_foreign_resource_ids_cursors_filters_and_parents_cannot_cross_tenant(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    headers = mutation_headers(info)
    for method, path, payload in operations(env):
        if path in {"/api/v1/devices", "/api/v1/capture-segments", "/api/v1/device-mappings"}:
            if method == "GET":
                response = env.auth.client.get(path, params={"after": env.device["id"]})
                assert response.status_code == 200 and response.json()["items"] == []
            continue
        response = env.auth.client.request(method, path, json=payload, headers=headers)
        assert response.status_code == 404, (method, path, response.text)
    for field, value in [
        ("device_id", env.device["id"]),
        ("capture_segment_id", env.segment["id"]),
    ]:
        assert (
            env.auth.client.get("/api/v1/device-mappings", params={field: value}).status_code == 404
        )
    assert (
        env.auth.client.post(
            "/api/v1/device-mappings", headers=headers, json=mapping_body(env)
        ).status_code
        == 404
    )
    # A local device with a foreign segment is also rejected before creating a mapping.
    own = env.auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={"asset_tag": "LOCAL-01", "name": "Fictional", "profile": "other"},
    )
    assert own.status_code == 201
    assert (
        env.auth.client.post(
            "/api/v1/device-mappings",
            headers=headers,
            json=mapping_body(env, device_id=own.json()["id"]),
        ).status_code
        == 404
    )


def test_bounded_keyset_pages_and_mapping_revision_history(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    for tag in ["DEV-IP-01", "DEV-VENT-01"]:
        assert (
            env.auth.client.post(
                "/api/v1/devices",
                headers=headers,
                json={"asset_tag": tag, "name": "Fictional", "profile": "other"},
            ).status_code
            == 201
        )
    ids = []
    cursor = None
    while True:
        params = {"limit": 1}
        if cursor is not None:
            params["after"] = cursor
        page = env.auth.client.get("/api/v1/devices", params=params).json()
        ids.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(ids) == len(set(ids)) == 3
    path = f"/api/v1/device-mappings/{env.mapping['id']}/revisions"
    env.auth.clock.now += timedelta(seconds=1)
    response = env.auth.client.post(path, headers=headers, json=publication(env, state="retired"))
    assert response.status_code == 201 and response.json()["version"] == 2
    first = env.auth.client.get(path, params={"limit": 1}).json()
    assert first["items"][0] == env.revision and first["next_version"] == 1
    second = env.auth.client.get(path, params={"after_version": 1}).json()
    assert second["items"] == [response.json()] and second["next_version"] is None
    assert env.auth.client.patch(
        path + "/" + env.revision["id"], headers=headers, json={}
    ).status_code in {404, 405}
    for base in ["/api/v1/devices", "/api/v1/capture-segments", "/api/v1/device-mappings", path]:
        for limit in [0, 101]:
            assert env.auth.client.get(base, params={"limit": limit}).status_code == 422


@pytest.mark.parametrize("resource", ["device", "mapping"])
def test_concurrent_inventory_edits_use_one_version_and_audit(
    inventory_env: InventoryEnvironment,
    resource: str,
) -> None:
    env = inventory_env
    env.auth.clock.now += timedelta(seconds=1)

    def change(number: int) -> int:
        if resource == "device":
            return env.auth.client.patch(
                f"/api/v1/devices/{env.device['id']}",
                headers=mutation_headers(env.info),
                json={"version": 1, "name": f"Fictional {number}"},
            ).status_code
        return env.auth.client.post(
            f"/api/v1/device-mappings/{env.mapping['id']}/revisions",
            headers=mutation_headers(env.info),
            json=publication(env, address=f"192.0.2.{20 + number}"),
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(change, range(2)))
    assert sorted(statuses) == ([200, 409] if resource == "device" else [201, 409])
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        action = "device.updated" if resource == "device" else "mapping.published"
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id, AuditEvent.action == action
                )
            )
            == 1
        )


@pytest.mark.parametrize("resource", ["device", "segment", "mapping", "revision", "archive"])
def test_inventory_commit_failure_rolls_back_domain_and_audit_without_leaking(
    inventory_env: InventoryEnvironment,
    resource: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    env = inventory_env
    env.auth.clock.now += timedelta(seconds=1)
    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope).checked_count
        counts = [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in [Device, CaptureSegment, DeviceMapping, MappingRevision]
        ]

    def fail_commit(session):
        raise RuntimeError("untrusted-commit-detail")

    factory = env.auth.app.state.session_factory
    event.listen(factory, "before_commit", fail_commit)
    try:
        selected = {"device": 7, "segment": 8, "mapping": 9, "revision": 11, "archive": 12}[
            resource
        ]
        method, path, payload = operations(env)[selected]
        response = env.auth.client.request(
            method, path, json=payload, headers=mutation_headers(env.info)
        )
    finally:
        event.remove(factory, "before_commit", fail_commit)
    assert response.status_code == 500 and "set-cookie" not in response.headers
    assert "untrusted-commit-detail" not in response.text + caplog.text
    assert env.auth.passphrase not in response.text + caplog.text
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).checked_count == before
        assert counts == [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in [Device, CaptureSegment, DeviceMapping, MappingRevision]
        ]
        assert (
            session.scalar(
                select(Device.version).where(
                    Device.tenant_id == env.auth.scope.tenant_id,
                    Device.id == UUID(env.device["id"]),
                )
            )
            == 1
        )
        assert (
            session.scalar(
                select(DeviceMapping.version).where(
                    DeviceMapping.tenant_id == env.auth.scope.tenant_id,
                    DeviceMapping.id == UUID(env.mapping["id"]),
                )
            )
            == 1
        )


def test_inventory_errors_spoofing_and_duplicate_labels_are_safe(
    inventory_env: InventoryEnvironment,
) -> None:
    env = inventory_env
    headers = mutation_headers(env.info)
    bad = env.auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={
            "asset_tag": "FAKE-01",
            "name": "Fictional",
            "profile": "other",
            "tenant_id": str(env.auth.foreign_scope.tenant_id),
        },
    )
    assert bad.status_code == 422
    assert str(env.auth.foreign_scope.tenant_id) not in bad.text
    assert (
        env.auth.client.post(
            "/api/v1/devices",
            headers=headers,
            json={"asset_tag": env.device["asset_tag"], "name": "Fictional", "profile": "other"},
        ).status_code
        == 409
    )
    assert (
        env.auth.client.post(
            "/api/v1/capture-segments",
            headers=headers,
            json={
                "slug": env.segment["slug"],
                "name": "Fictional",
                "capture_scope": "Synthetic fixtures only",
            },
        ).status_code
        == 409
    )
    assert (
        env.auth.client.post(
            "/api/v1/devices",
            headers={**headers, "Content-Type": "application/json"},
            content=b"x" * 4097,
        ).status_code
        == 413
    )
    for route in [
        f"/api/v1/devices/{uuid4()}",
        f"/api/v1/device-mappings/{uuid4()}/revisions",
        f"/api/v1/capture-segments/{uuid4()}",
    ]:
        assert env.auth.client.get(route).status_code == 404
    token = env.auth.client.cookies[COOKIE]
    env.auth.client.cookies.clear()
    assert (
        env.auth.client.get(
            "/api/v1/devices", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 401
    )
