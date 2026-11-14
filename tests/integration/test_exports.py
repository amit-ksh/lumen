import csv
import hashlib
import io
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.exports import service
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer
from tests.integration.test_event_reads import prepare as event_prepare
from tests.integration.test_investigation_reads import prepare as incident_prepare
from tests.integration.test_investigation_workflow import create

pytestmark = pytest.mark.postgres
PATH = "/api/v1/exports"


def selection(resource, records):
    return {"resource": resource, "records": records}


def send(env, info, payload):
    return env.auth.client.post(PATH, json=payload, headers=mutation_headers(info))


def exports(env):
    with transaction(env.auth.engine) as session:
        return list(
            session.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.action == "export.prepared",
                )
                .order_by(AuditEvent.sequence)
            )
        )


def decoded(receipt):
    assert receipt["byte_length"] == len(receipt["csv_content"].encode())
    assert receipt["content_sha256"] == hashlib.sha256(receipt["csv_content"].encode()).hexdigest()
    return list(
        csv.DictReader(io.StringIO(receipt["csv_content"].removeprefix("\ufeff"), newline=""))
    )


@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_selected_events_are_exact_ordered_minimized_and_committed_with_audit(sensor_env, role):
    env = sensor_env
    _, ids = event_prepare(env, fixture="failure-ties")
    info = signin(env.auth, role)
    requested = [{"kind": "event", "id": identifier} for identifier in ids[-2:][::-1]]
    response = send(env, info, selection("events", requested))
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["records"] == requested and receipt["row_count"] == 2
    assert (
        receipt["filename"] == "mediguard-events.csv"
        and response.headers["cache-control"] == "no-store"
    )
    rows = decoded(receipt)
    assert receipt["data_scope"] == "synthetic_lab"
    assert all(row["data_scope"] == "'synthetic_lab" for row in rows)
    assert [r["id"] for r in rows] == ["'" + r["id"] for r in requested]
    assert all(r["observed_at"] != r["received_at"] for r in rows)
    assert "tenant_id" not in rows[0] and env.token not in response.text
    recorded = exports(env)
    assert len(recorded) == 1 and str(recorded[0].resource_id) == receipt["export_id"]
    assert str(recorded[0].request_id) == response.headers["x-request-id"]
    facts = recorded[0].details["export"]
    assert facts["record_count"] == 2 and facts["content_sha256"] == receipt["content_sha256"]
    assert recorded[0].user_actor_id == env.auth.ids[role]
    assert (
        facts["selection_sha256"]
        == hashlib.sha256(
            json.dumps(
                selection("events", requested), sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
    )
    assert not any(identifier in str(recorded[0].details) for identifier in ids)
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
    if role == "admin":
        audit = env.auth.client.get("/api/v1/audit-events", params={"action": "export.prepared"})
        assert audit.status_code == 200, audit.text
        assert audit.json()["items"][0]["metadata"]["export"] == facts


@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_all_incident_kinds_use_one_snapshot_and_preserve_missing_manual_source_time(
    sensor_env, role
):
    env = sensor_env
    incident_prepare(env, collide=True)
    info = signin(env.auth, role)
    manual = create(env, info)
    items = env.auth.client.get("/api/v1/incidents").json()["items"]
    requested = [{"kind": r["kind"], "id": r["id"]} for r in items]
    assert {r["kind"] for r in requested} == {"manual", "network", "sensor"}
    selects = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT") and "manual_incidents" in statement:
            selects.append(statement)

    event.listen(env.auth.engine, "before_cursor_execute", observe)
    try:
        result = send(env, info, selection("incidents", requested))
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", observe)
    assert len(selects) == 1 and "UNION ALL" in selects[0]
    assert result.status_code == 200, result.text
    rows = decoded(result.json())
    assert result.json()["data_scope"] == "synthetic_lab"
    assert all(row["data_scope"] == "'synthetic_lab" for row in rows)
    assert [(r["kind"], r["id"]) for r in rows] == [
        ("'" + r["kind"], "'" + r["id"]) for r in requested
    ]
    original = next(r for r in rows if r["id"] == "'" + manual["incident_id"])
    assert original["first_seen_at"] == original["last_seen_at"] == ""
    assert original["time_basis"] == "'human_record_time" and original["severity_max"] == ""
    assert len(exports(env)) == 1


@pytest.mark.parametrize("resource", ["events", "incidents"])
@pytest.mark.parametrize("authority", ["anonymous", "viewer", "foreign", "sensor"])
def test_exports_keep_role_credential_and_foreign_tenant_boundaries(
    sensor_env, authority, resource
):
    env = sensor_env
    if resource == "events":
        _, ids = event_prepare(env)
        records = [{"kind": "event", "id": ids[0]}]
    else:
        incident_prepare(env)
        create(env, signin(env.auth))
        records = [
            {"kind": r["kind"], "id": r["id"]}
            for r in env.auth.client.get("/api/v1/incidents").json()["items"]
        ]
        assert {r["kind"] for r in records} == {"manual", "network", "sensor"}
        ids = [r["id"] for r in records]
    info = signin(
        env.auth,
        "viewer" if authority == "viewer" else "foreign" if authority == "foreign" else "admin",
        tenant="lab-b" if authority == "foreign" else "lab-a",
    )
    headers = mutation_headers(info)
    if authority in {"anonymous", "sensor"}:
        env.auth.client.cookies.clear()
        if authority == "sensor":
            headers.update(bearer(env))
    response = env.auth.client.post(PATH, json=selection(resource, records), headers=headers)
    assert response.status_code == (
        404 if authority == "foreign" else 403 if authority == "viewer" else 401
    )
    assert all(identifier not in response.text for identifier in ids)
    assert "csv_content" not in response.text and exports(env) == []


@pytest.mark.parametrize(
    "failure", ["missing_csrf", "origin", "query", "extra_body", "large_body", "large_alias"]
)
def test_export_boundary_rejects_unsafe_requests_without_audit(sensor_env, failure):
    env = sensor_env
    _, ids = event_prepare(env)
    info = signin(env.auth)
    payload = selection("events", [{"kind": "event", "id": ids[0]}])
    headers = mutation_headers(info)
    params = {}
    expected = 422
    if failure == "missing_csrf":
        headers.pop("X-CSRF-Token")
        expected = 403
    elif failure == "origin":
        headers["Origin"] = "https://untrusted.invalid"
        expected = 403
    elif failure == "query":
        params["tenant_id"] = str(env.auth.scope.tenant_id)
    else:
        payload["extra"] = "x" * (16384 if failure in {"large_body", "large_alias"} else 1)
        expected = 413 if failure in {"large_body", "large_alias"} else 422
    response = env.auth.client.post(
        PATH + "/" if failure == "large_alias" else PATH,
        json=payload,
        headers=headers,
        params=params,
        follow_redirects=False,
    )
    assert (
        response.status_code == expected
        and "csv_content" not in response.text
        and exports(env) == []
    )


def test_missing_selection_has_no_partial_output_and_audit_failure_rolls_back(
    sensor_env, monkeypatch
):
    env = sensor_env
    _, ids = event_prepare(env)
    info = signin(env.auth)
    payload = selection(
        "events", [{"kind": "event", "id": ids[0]}, {"kind": "event", "id": str(uuid4())}]
    )
    rejected = send(env, info, payload)
    assert rejected.status_code == 404 and ids[0] not in rejected.text and exports(env) == []
    original = service.append_audit

    def failure(*args, **kwargs):
        original(*args, **kwargs)
        raise SQLAlchemyError("synthetic audit failure")

    monkeypatch.setattr(service, "append_audit", failure)
    payload["records"] = payload["records"][:1]
    result = send(env, info, payload)
    assert result.status_code == 503 and "csv_content" not in result.text and exports(env) == []
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


def test_export_user_rate_limit_recovers_and_never_adds_an_audit_for_rejection(sensor_env):
    env = sensor_env
    _, ids = event_prepare(env)
    info = signin(env.auth)
    payload = selection("events", [{"kind": "event", "id": ids[0]}])
    for _ in range(10):
        assert send(env, info, payload).status_code == 200
    result = send(env, info, payload)
    assert result.status_code == 429 and len(exports(env)) == 10
    env.auth.clock.now += timedelta(seconds=61)
    assert send(env, info, payload).status_code == 200 and len(exports(env)) == 11


def test_export_byte_limit_failure_does_not_commit_preparation_audit(sensor_env, monkeypatch):
    env = sensor_env
    _, ids = event_prepare(env)
    info = signin(env.auth)
    monkeypatch.setattr(service, "MAX_CSV_BYTES", 8)
    result = send(env, info, selection("events", [{"kind": "event", "id": ids[0]}]))
    assert result.status_code == 413 and "csv_content" not in result.text and exports(env) == []


def test_manual_incident_formula_text_is_escaped_through_the_real_http_export(auth_env):
    env = auth_env
    info = signin(env)
    title = '=1+1,"quoted"'
    created = env.client.post(
        "/api/v1/incidents",
        headers=mutation_headers(info),
        json={
            "operation_id": str(uuid4()),
            "title": title,
            "summary": "Reviewed synthetic literal text.",
        },
    )
    assert created.status_code == 200, created.text
    result = env.client.post(
        PATH,
        headers=mutation_headers(info),
        json=selection("incidents", [{"kind": "manual", "id": created.json()["incident_id"]}]),
    )
    assert result.status_code == 200, result.text
    rows = decoded(result.json())
    assert result.json()["data_scope"] == "synthetic_lab"
    assert all(row["data_scope"] == "'synthetic_lab" for row in rows)
    assert len(rows) == 1 and rows[0]["title"] == "'" + title
