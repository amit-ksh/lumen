"""Private saved predicates through the authenticated real PostgreSQL API."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.saved_filters import service
from mediguard_api.saved_filters.models import SavedFilter
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer
from tests.integration.test_event_reads import prepare as prepare_events

pytestmark = pytest.mark.postgres
ROOT = "/api/v1/saved-filters"


def test_saved_filter_round_trip_and_noop(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    payload = {
        "name": "  Fictional failures  ",
        "selection": {"resource": "events", "filters": {"origin_port": 0, "transport": "tcp"}},
    }
    response = env.client.post(ROOT, json=payload, headers=headers)
    assert response.status_code == 201, response.text
    saved = response.json()
    assert saved["name"] == "Fictional failures"
    assert saved["owner_id"] == str(env.ids["analyst"])
    assert saved["tenant_id"] == str(env.scope.tenant_id)
    assert saved["version"] == saved["schema_version"] == 1
    path = ROOT + "/" + saved["id"]
    assert env.client.get(path).json() == saved
    assert env.client.get(ROOT, params={"resource": "events"}).json() == {"items": [saved]}
    update = {"version": 1, "name": saved["name"], "selection": payload["selection"]}
    assert env.client.patch(path, json=update, headers=headers).json() == saved
    update["name"] = "Reviewed failures"
    changed = env.client.patch(path, json=update, headers=headers)
    assert changed.status_code == 200, changed.text
    assert changed.json()["version"] == 2
    assert env.client.patch(path, json=update, headers=headers).status_code == 409
    assert (
        env.client.request("DELETE", path, json={"version": 1}, headers=headers).status_code == 409
    )
    removed = env.client.request("DELETE", path, json={"version": 2}, headers=headers)
    assert removed.status_code == 200, removed.text
    assert removed.json()["deleted_version"] == 2
    assert env.client.get(path).status_code == 404
    assert env.client.get(ROOT, params={"resource": "events"}).json() == {"items": []}


def payload(resource="events", name="Fictional preference", **filters):
    return {"name": name, "selection": {"resource": resource, "filters": filters}}


def audits(env):
    with transaction(env.engine) as session:
        return list(
            session.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.resource_type == "saved_filter",
                )
                .order_by(AuditEvent.sequence)
            )
        )


def insert_filters(env, count, resource="events", owner="analyst"):
    with transaction(env.engine) as session:
        session.add_all(
            [
                SavedFilter(
                    id=uuid4(),
                    tenant_id=env.scope.tenant_id,
                    owner_id=env.ids[owner],
                    name=f"Fictional {index:02}",
                    resource=resource,
                    schema_version=1,
                    version=1,
                    filters={},
                    created_at=env.clock(),
                    updated_at=env.clock(),
                )
                for index in range(count)
            ]
        )


@pytest.mark.parametrize("resource", ["events", "alerts", "incidents"])
@pytest.mark.parametrize("other", ["admin", "viewer", "foreign"])
def test_every_item_operation_hides_same_tenant_other_owner_and_foreign_tenant(
    auth_env, resource, other
):
    env = auth_env
    info = signin(env, "analyst")
    saved = env.client.post(ROOT, headers=mutation_headers(info), json=payload(resource)).json()
    path = ROOT + "/" + saved["id"]
    headers = mutation_headers(
        signin(env, other, tenant="lab-b" if other == "foreign" else "lab-a")
    )
    assert env.client.get(path).status_code == 404
    assert (
        env.client.patch(
            path, headers=headers, json={"version": 1, **payload(resource)}
        ).status_code
        == 404
    )
    assert (
        env.client.request("DELETE", path, headers=headers, json={"version": 1}).status_code == 404
    )
    listed = env.client.get(ROOT, params={"resource": resource})
    assert listed.status_code == (403 if other == "viewer" and resource == "events" else 200)
    if listed.status_code == 200:
        assert listed.json() == {"items": []}
    assert len(audits(env)) == 1


@pytest.mark.parametrize("resource", ["events", "alerts", "incidents"])
def test_viewer_preferences_keep_current_resource_authority(auth_env, resource):
    env = auth_env
    headers = mutation_headers(signin(env, "viewer"))
    made = env.client.post(ROOT, headers=headers, json=payload(resource))
    assert made.status_code == (403 if resource == "events" else 201), made.text
    if resource != "events":
        path = ROOT + "/" + made.json()["id"]
        assert env.client.get(path).status_code == 200
        assert (
            env.client.patch(
                path,
                headers=headers,
                json={"version": 1, **payload(resource, "Reviewed preference")},
            ).status_code
            == 200
        )
        assert (
            env.client.request("DELETE", path, headers=headers, json={"version": 2}).status_code
            == 200
        )


@pytest.mark.parametrize("operation", ["list", "detail", "create", "update", "delete"])
def test_anonymous_and_sensor_credentials_are_not_user_preference_authority(auth_env, operation):
    env = auth_env
    target = ROOT if operation in {"list", "create"} else ROOT + "/" + str(uuid4())
    method = {
        "list": "GET",
        "detail": "GET",
        "create": "POST",
        "update": "PATCH",
        "delete": "DELETE",
    }[operation]
    body = (
        payload()
        if operation == "create"
        else {"version": 1, **payload()}
        if operation == "update"
        else {"version": 1}
        if operation == "delete"
        else None
    )
    for headers in ({}, {"Authorization": "Bearer invalid-sensor-proof"}):
        kwargs = (
            {"params": {"resource": "events"}}
            if operation == "list"
            else {"json": body}
            if body
            else {}
        )
        assert env.client.request(method, target, headers=headers, **kwargs).status_code == 401
    assert not audits(env)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "http://untrusted.invalid"},
        {"Origin": "http://127.0.0.1:3000", "X-CSRF-Token": "invalid"},
    ],
)
def test_mutations_require_current_origin_and_csrf(auth_env, headers):
    env = auth_env
    info = signin(env, "analyst")
    saved = env.client.post(ROOT, headers=mutation_headers(info), json=payload()).json()
    path = ROOT + "/" + saved["id"]
    assert env.client.post(ROOT, headers=headers, json=payload(name="Other")).status_code == 403
    assert (
        env.client.patch(path, headers=headers, json={"version": 1, **payload()}).status_code == 403
    )
    assert (
        env.client.request("DELETE", path, headers=headers, json={"version": 1}).status_code == 403
    )
    assert len(audits(env)) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": " "},
        {"name": "x" * 65},
        {"name": "line\nbreak"},
        {"name": "line\u0085break"},
        {"name": "line\u2028break"},
        {"name": "line\u2029break"},
        {"tenant_id": str(uuid4())},
        {"owner_id": str(uuid4())},
        {"id": str(uuid4())},
        {"selection": {"resource": "events", "filters": {"limit": 10}}},
        {"selection": {"resource": "events", "filters": {"after": "invalid"}}},
        {"selection": {"resource": "events", "filters": {"origin_port": True}}},
        {"selection": {"resource": "events", "filters": {"responder_port": 65536}}},
        {"selection": {"resource": "events", "filters": {"origin_ip": "not-an-address"}}},
        {"selection": {"resource": "alerts", "filters": {"kind": "manual"}}},
        {"selection": {"resource": "alerts", "filters": {"status": "resolved"}}},
        {
            "selection": {
                "resource": "incidents",
                "filters": {
                    "created_from": "2026-11-05T00:00:00Z",
                    "created_until": "2026-11-04T00:00:00Z",
                },
            }
        },
    ],
)
def test_closed_saved_predicates_reject_malformed_or_spoofed_data(auth_env, changes):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    response = env.client.post(ROOT, headers=headers, json={**payload(), **changes})
    assert response.status_code == 422, response.text
    assert not audits(env)


@pytest.mark.parametrize(
    "field", ["device_id", "sensor_id", "capture_segment_id", "source_session_id"]
)
def test_missing_or_foreign_reference_is_generic_404(auth_env, field):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    response = env.client.post(ROOT, headers=headers, json=payload(**{field: str(uuid4())}))
    assert response.status_code == 404, response.text
    assert not audits(env)


def test_owned_inventory_predicates_validate_tenant_without_freezing_results(inventory_env):
    env = inventory_env.auth
    headers = mutation_headers(signin(env, "analyst"))
    response = env.client.post(
        ROOT,
        headers=headers,
        json=payload(
            device_id=inventory_env.device["id"], capture_segment_id=inventory_env.segment["id"]
        ),
    )
    assert response.status_code == 201, response.text
    saved = response.json()
    headers = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    assert (
        env.client.post(
            ROOT, headers=headers, json=payload(device_id=inventory_env.device["id"])
        ).status_code
        == 404
    )
    headers = mutation_headers(signin(env, "analyst"))
    assert (
        env.client.patch(
            ROOT + "/" + saved["id"],
            headers=headers,
            json={"version": 1, **payload(device_id=str(uuid4()))},
        ).status_code
        == 404
    )
    assert len(audits(env)) == 1


def test_names_normalize_unique_per_owner_resource_and_audit_omits_content(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    body = payload(name="  Cafe\u0301 private  ", origin_ip="2001:0db8::1")
    made = env.client.post(ROOT, headers=headers, json=body)
    assert made.status_code == 201, made.text
    saved = made.json()
    assert saved["name"] == "Caf\u00e9 private"
    assert saved["selection"]["filters"]["origin_ip"] == "2001:db8::1"
    assert env.client.post(ROOT, headers=headers, json=body).status_code == 409
    assert (
        env.client.post(ROOT, headers=headers, json=payload("alerts", saved["name"])).status_code
        == 201
    )
    headers2 = mutation_headers(signin(env, "admin"))
    assert env.client.post(ROOT, headers=headers2, json=body).status_code == 201
    path = ROOT + "/" + saved["id"]
    headers = mutation_headers(signin(env, "analyst"))
    assert env.client.patch(path, headers=headers, json={"version": 1, **body}).status_code == 200
    assert (
        env.client.patch(
            path,
            headers=headers,
            json={"version": 1, **payload(name="Reviewed secret name", origin_ip="192.0.2.7")},
        ).status_code
        == 200
    )
    assert (
        env.client.request("DELETE", path, headers=headers, json={"version": 2}).status_code == 200
    )
    recorded = audits(env)
    assert [row.action for row in recorded if str(row.resource_id) == saved["id"]] == [
        "saved_filter.created",
        "saved_filter.updated",
        "saved_filter.deleted",
    ]
    assert all(set(row.details) == {"outcome", "fields_changed", "reason_code"} for row in recorded)
    assert all(
        "private" not in json.dumps(row.details) and "192.0.2" not in json.dumps(row.details)
        for row in recorded
    )
    with transaction(env.engine) as session:
        assert session.get(SavedFilter, UUID(saved["id"])) is None
        assert verify_chain(session, env.scope).valid


def test_quota_is_per_resource_and_concurrent_creation_cannot_exceed_it(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    insert_filters(env, 49)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda name: env.client.post(ROOT, headers=headers, json=payload(name=name)),
                ["Concurrent A", "Concurrent B"],
            )
        )
    assert sorted(result.status_code for result in results) == [201, 409]
    assert len(env.client.get(ROOT, params={"resource": "events"}).json()["items"]) == 50
    assert env.client.post(ROOT, headers=headers, json=payload("alerts")).status_code == 201
    assert len(audits(env)) == 2


def test_concurrent_updates_allow_only_one_expected_version(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    made = env.client.post(ROOT, headers=headers, json=payload()).json()
    path = ROOT + "/" + made["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda name: env.client.patch(
                    path, headers=headers, json={"version": 1, **payload(name=name)}
                ),
                ["Reviewed A", "Reviewed B"],
            )
        )
    assert sorted(result.status_code for result in results) == [200, 409]
    assert env.client.get(path).json()["version"] == 2
    assert len(audits(env)) == 2


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_audit_failure_rolls_back_the_whole_preference_change(auth_env, monkeypatch, operation):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    made = env.client.post(ROOT, headers=headers, json=payload()).json()
    path = ROOT + "/" + made["id"]

    def fail(*args, **kwargs):
        raise SQLAlchemyError("private exception must not escape")

    monkeypatch.setattr(service, "append_audit", fail)
    if operation == "create":
        response = env.client.post(ROOT, headers=headers, json=payload(name="Other"))
    elif operation == "update":
        response = env.client.patch(
            path, headers=headers, json={"version": 1, **payload(name="Other")}
        )
    else:
        response = env.client.request("DELETE", path, headers=headers, json={"version": 1})
    assert response.status_code == 503
    assert "private exception" not in response.text
    assert env.client.get(path).json() == made
    assert len(audits(env)) == 1


@pytest.mark.parametrize(
    "filters",
    [{"origin_ip": "private-invalid-address"}, {"origin_port": "443"}, {"origin_port": None}],
)
def test_invalid_or_noncanonical_database_projection_fails_closed(auth_env, filters):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    made = env.client.post(ROOT, headers=headers, json=payload()).json()
    with transaction(env.engine) as session:
        row = session.scalar(
            select(SavedFilter).where(
                SavedFilter.tenant_id == env.scope.tenant_id, SavedFilter.id == UUID(made["id"])
            )
        )
        row.filters = filters
    response = env.client.get(ROOT + "/" + made["id"])
    assert response.status_code == 503
    assert "private-invalid-address" not in response.text
    assert env.client.get(ROOT, params={"resource": "events"}).status_code == 503


def test_query_and_byte_bounds_apply_to_collection_item_and_aliases(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    assert (
        env.client.get(ROOT, params={"resource": "events", "after": "invalid"}).status_code == 422
    )
    assert env.client.get(ROOT + "?resource=events&resource=alerts").status_code == 422
    assert env.client.get(ROOT).status_code == 422
    for path in (ROOT, ROOT + "/", ROOT + "/" + str(uuid4())):
        response = env.client.post(
            path,
            headers={**headers, "Content-Type": "application/json"},
            content='{"padding":"' + "x" * 8192 + '"}',
        )
        assert response.status_code == 413
    assert not audits(env)


def test_write_rate_limit_does_not_roll_back_its_counter(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    for _ in range(30):
        assert (
            env.client.post(ROOT, headers=headers, json=payload(device_id=str(uuid4()))).status_code
            == 404
        )
    response = env.client.post(ROOT, headers=headers, json=payload())
    assert response.status_code == 429
    assert not audits(env)


def test_nonempty_downgrade_refuses_to_destroy_preferences(auth_env):
    env = auth_env
    made = env.client.post(ROOT, headers=mutation_headers(signin(env, "analyst")), json=payload())
    assert made.status_code == 201
    with pytest.raises(RuntimeError, match="explicitly reviewed"), env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0018_workspace_settings")
    assert env.client.get(ROOT + "/" + made.json()["id"]).status_code == 200


def test_resource_is_immutable_and_maximum_version_still_permits_noop_and_delete(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    made = env.client.post(ROOT, headers=headers, json=payload()).json()
    path = ROOT + "/" + made["id"]
    assert (
        env.client.patch(
            path, headers=headers, json={"version": 1, **payload("incidents")}
        ).status_code
        == 422
    )
    with transaction(env.engine) as session:
        row = session.scalar(
            select(SavedFilter).where(
                SavedFilter.tenant_id == env.scope.tenant_id, SavedFilter.id == UUID(made["id"])
            )
        )
        row.version = 2**31 - 1
    assert (
        env.client.patch(
            path, headers=headers, json={"version": 2**31 - 1, **payload()}
        ).status_code
        == 200
    )
    assert (
        env.client.patch(
            path, headers=headers, json={"version": 2**31 - 1, **payload(name="Changed")}
        ).status_code
        == 409
    )
    assert (
        env.client.request("DELETE", path, headers=headers, json={"version": 2**31 - 1}).status_code
        == 200
    )


def test_corrupt_over_quota_page_fails_closed_without_unbounded_results(auth_env):
    env = auth_env
    signin(env, "analyst")
    insert_filters(env, 51)
    assert env.client.get(ROOT, params={"resource": "events"}).status_code == 503


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_commit_failure_never_returns_success_or_persists_domain_or_audit(
    auth_env, operation, caplog
):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    saved = env.client.post(ROOT, headers=headers, json=payload()).json()
    path = ROOT + "/" + saved["id"]
    factory = env.app.state.session_factory

    def fail_commit(session):
        raise RuntimeError("private-saved-filter-commit-error")

    event.listen(factory, "before_commit", fail_commit)
    try:
        if operation == "create":
            response = env.client.post(ROOT, headers=headers, json=payload(name="Other"))
        elif operation == "update":
            response = env.client.patch(
                path, headers=headers, json={"version": 1, **payload(name="Other")}
            )
        else:
            response = env.client.request("DELETE", path, headers=headers, json={"version": 1})
    finally:
        event.remove(factory, "before_commit", fail_commit)
    assert response.status_code == 500
    assert "private-saved-filter-commit-error" not in response.text + caplog.text
    assert "set-cookie" not in response.headers
    assert env.client.get(path).json() == saved
    assert len(audits(env)) == 1


def test_saved_source_predicates_apply_to_existing_metadata_reads_and_reject_foreign_parents(
    sensor_env,
):
    env = sensor_env.auth
    source, identifiers = prepare_events(sensor_env)
    headers = mutation_headers(signin(env, "analyst"))
    body = payload(
        sensor_id=sensor_env.sensor["id"],
        capture_segment_id=sensor_env.segment["id"],
        source_session_id=source["id"],
    )
    response = env.client.post(ROOT, headers=headers, json=body)
    assert response.status_code == 201, response.text
    filters = {
        key: value
        for key, value in response.json()["selection"]["filters"].items()
        if value is not None
    }
    matched = env.client.get("/api/v1/events", params=filters)
    assert matched.status_code == 200, matched.text
    assert [row["id"] for row in matched.json()["items"]] == identifiers
    foreign_headers = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    for key, value in body["selection"]["filters"].items():
        assert (
            env.client.post(ROOT, headers=foreign_headers, json=payload(**{key: value})).status_code
            == 404
        )
    env.client.cookies.clear()
    assert env.client.post(ROOT, headers=bearer(sensor_env), json=payload()).status_code == 401
    assert len(audits(env)) == 1


def test_role_change_blocks_owned_event_preferences_but_preserves_owned_viewer_resources(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    event_saved = env.client.post(ROOT, headers=headers, json=payload()).json()
    alert_saved = env.client.post(ROOT, headers=headers, json=payload("alerts")).json()
    admin = mutation_headers(signin(env, "admin"))
    changed = env.client.patch(
        "/api/v1/users/" + str(env.ids["analyst"]),
        headers=admin,
        json={"version": 1, "role": "viewer"},
    )
    assert changed.status_code == 200, changed.text
    headers = mutation_headers(signin(env, "analyst"))
    path = ROOT + "/" + event_saved["id"]
    assert env.client.get(path).status_code == 403
    assert (
        env.client.patch(path, headers=headers, json={"version": 1, **payload()}).status_code == 403
    )
    assert (
        env.client.request("DELETE", path, headers=headers, json={"version": 1}).status_code == 403
    )
    assert env.client.get(ROOT + "/" + alert_saved["id"]).status_code == 200
    assert env.client.post(ROOT, headers=headers, json=payload("incidents")).status_code == 201
