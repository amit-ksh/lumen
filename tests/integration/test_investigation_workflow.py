from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.investigations.models import (
    InvestigationHistory,
    InvestigationNote,
    InvestigationReceipt,
    ManualIncident,
    ManualIncidentAlert,
)
from sqlalchemy import event, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch, prepare
from tests.integration.test_sensor_gaps import drain as gap_drain
from tests.integration.test_sensor_gaps import heartbeat

pytestmark = pytest.mark.postgres


def write(env, info, path, payload, *, method="POST", kind=None):
    return env.auth.client.request(
        method,
        path,
        params={"kind": kind} if kind else {},
        headers=mutation_headers(info),
        json=payload,
    )


def create(env, info):
    payload = {
        "operation_id": str(uuid4()),
        "title": "Synthetic manual investigation",
        "summary": "Human investigation of reviewed synthetic metadata.",
    }
    result = write(env, info, INCIDENTS, payload)
    assert result.status_code == 200, result.text
    assert write(env, info, INCIDENTS, payload).json() == result.json()
    return result.json()


@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_manual_create_attach_note_assign_resolve_reopen_and_original_receipts(sensor_env, role):
    env = sensor_env
    prepare(env)
    info = signin(env.auth, role)
    result = create(env, info)
    identifier, version = result["incident_id"], 1
    path = INCIDENTS + "/" + identifier
    case = fetch(env.auth.client, path, kind="manual")
    assert case["severity_max"] is None and case["alert_count"] == 0
    assert case["time_basis"] == "human_record_time" and "first_seen_at" not in case
    assert fetch(env.auth.client, path + "/alerts", kind="manual")["items"] == []
    linked = []
    for kind in ("sensor", "network"):
        alert = fetch(env.auth.client, ALERTS, kind=kind)["items"][0]
        payload = {
            "operation_id": str(uuid4()),
            "expected_version": version,
            "rationale": "Human correlation of synthetic alert evidence",
            "alert_kind": kind,
            "alert_id": alert["id"],
        }
        response = write(env, info, path + "/alerts", payload, kind="manual")
        assert response.status_code == 200, response.text
        version += 1
        assert response.json()["resulting_version"] == version
        assert write(env, info, path + "/alerts", payload, kind="manual").json() == response.json()
        linked.append(alert)
    assert fetch(env.auth.client, path, kind="manual")["severity_max"] == "medium"
    assert {
        (a["kind"], a["id"])
        for a in fetch(env.auth.client, path + "/alerts", kind="manual")["items"]
    } == {(a["kind"], a["id"]) for a in linked}
    body = "Reviewed synthetic evidence.\n<script>inert human annotation</script>"
    note_payload = {"operation_id": str(uuid4()), "expected_version": version, "body": body}
    note = write(env, info, path + "/notes", note_payload, kind="manual")
    assert note.status_code == 200, note.text
    version += 1
    people = fetch(env.auth.client, "/api/v1/investigation-assignees")["items"]
    assert {p["role"] for p in people} == {"admin", "analyst"}
    assignment = {
        "operation_id": str(uuid4()),
        "expected_version": version,
        "rationale": "Assign human investigation to a lab analyst",
        "assigned_user_id": str(env.auth.ids["analyst"]),
    }
    assert (
        write(
            env, info, path + "/assignment", assignment, method="PATCH", kind="manual"
        ).status_code
        == 200
    )
    version += 1
    for status in ("under_review", "resolved"):
        response = write(
            env,
            info,
            path + "/status",
            {
                "operation_id": str(uuid4()),
                "expected_version": version,
                "rationale": "Human review of synthetic evidence completed",
                "status": status,
            },
            method="PATCH",
            kind="manual",
        )
        assert response.status_code == 200, response.text
        version += 1
    resolved = fetch(env.auth.client, path, kind="manual")
    assert resolved["status"] == "resolved" and resolved["resolution_reason"]
    reopened = write(
        env,
        info,
        path + "/reopen",
        {
            "operation_id": str(uuid4()),
            "expected_version": version,
            "rationale": "Additional synthetic evidence needs review",
        },
        kind="manual",
    )
    assert reopened.status_code == 200, reopened.text
    version += 1
    current = fetch(env.auth.client, path, kind="manual")
    assert current["status"] == "open" and current["resolution_reason"] is None
    assert current["version"] == version
    assert write(env, info, path + "/notes", note_payload, kind="manual").json() == note.json()
    assert fetch(env.auth.client, path, kind="manual") == current
    notes = fetch(env.auth.client, path + "/notes", kind="manual")["items"]
    assert len(notes) == 1 and notes[0]["body"] == body
    history = fetch(env.auth.client, path + "/history", kind="manual")
    assert len(history["items"]) == version
    assert history["anchor"]["provenance"] == "registered_state"
    assert {h["version"] for h in history["items"]} == set(range(1, version + 1))
    assert [h["version"] for h in history["items"]] == list(range(version, 0, -1))
    assert next(h for h in history["items"] if h["action"] == "noted")["note_id"] == notes[0]["id"]
    assert {
        (h["alert_ref"]["kind"], h["alert_ref"]["id"])
        for h in history["items"]
        if h["action"] == "attached"
    } == {(a["kind"], a["id"]) for a in linked}
    assert any(
        h["action"] == "reopened" and h["before_state"]["resolution_reason"]
        for h in history["items"]
    )
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        assert session.scalar(select(func.count()).select_from(InvestigationNote)) == 1


@pytest.mark.parametrize("kind", ["network", "sensor"])
def test_automatic_groups_support_human_notes_resolution_and_explicit_reopen(sensor_env, kind):
    env = sensor_env
    prepare(env)
    info = signin(env.auth, "analyst")
    item = fetch(env.auth.client, INCIDENTS, kind=kind)["items"][0]
    path = INCIDENTS + "/" + item["id"]
    anchor = fetch(env.auth.client, path + "/history", kind=kind)
    assert anchor["items"] == [] and anchor["anchor"]["state"]["version"] == 1
    response = write(
        env,
        info,
        path + "/status",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "status": "resolved",
            "rationale": "Human review of synthetic case complete",
        },
        method="PATCH",
        kind=kind,
    )
    assert response.status_code == 200, response.text
    if kind == "sensor":
        env.auth.clock.now += timedelta(seconds=20)
        assert heartbeat(env).status_code == 200
        gap_drain(env)
    current = fetch(env.auth.client, path, kind=kind)
    assert current["status"] == "resolved" and current["version"] == 2
    response = write(
        env,
        info,
        path + "/reopen",
        {
            "operation_id": str(uuid4()),
            "expected_version": 2,
            "rationale": "Human explicitly reopens synthetic investigation",
        },
        kind=kind,
    )
    assert response.status_code == 200, response.text
    assert fetch(env.auth.client, path, kind=kind)["status"] == "open"


def note_payload(version=1, operation=None, body="Synthetic human note"):
    return {"operation_id": str(operation or uuid4()), "expected_version": version, "body": body}


def test_viewer_unauthenticated_bearer_csrf_and_foreign_parent_boundaries(sensor_env):
    from tests.integration.sensor_support import bearer

    env = sensor_env
    created = create(env, env.info)
    path = INCIDENTS + "/" + created["incident_id"]
    info = signin(env.auth, "viewer")
    requests = [
        (
            "POST",
            INCIDENTS,
            {
                "operation_id": str(uuid4()),
                "title": "Synthetic case",
                "summary": "Synthetic investigation summary",
            },
        ),
        ("POST", path + "/notes", note_payload()),
        (
            "POST",
            path + "/alerts",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "rationale": "Synthetic linked evidence",
                "alert_kind": "network",
                "alert_id": str(uuid4()),
            },
        ),
        (
            "PATCH",
            path + "/assignment",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "rationale": "Synthetic assignment review",
                "assigned_user_id": None,
            },
        ),
        (
            "PATCH",
            path + "/status",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "rationale": "Synthetic status review",
                "status": "resolved",
            },
        ),
        (
            "POST",
            path + "/reopen",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "rationale": "Synthetic explicit reopen",
            },
        ),
    ]
    for method, target, payload in requests:
        assert (
            write(
                env,
                info,
                target,
                payload,
                method=method,
                kind="manual" if target != INCIDENTS else None,
            ).status_code
            == 403
        )
    assert env.auth.client.get("/api/v1/investigation-assignees").status_code == 403
    for suffix in ("/notes", "/history"):
        assert fetch(env.auth.client, path + suffix, kind="manual")
    env.auth.client.cookies.clear()
    for method, target, payload in requests:
        assert (
            env.auth.client.request(
                method,
                target,
                params={"kind": "manual"} if target != INCIDENTS else {},
                headers=bearer(env),
                json=payload,
            ).status_code
            == 401
        )
    info = signin(env.auth)
    for headers in [
        {},
        {"Origin": "https://other.invalid", "X-CSRF-Token": info["csrf_token"]},
        {"Origin": "http://127.0.0.1:3000", "X-CSRF-Token": "wrong"},
    ]:
        assert (
            env.auth.client.post(
                path + "/notes", params={"kind": "manual"}, headers=headers, json=note_payload()
            ).status_code
            == 403
        )
    foreign = signin(env.auth, "foreign", tenant="lab-b")
    for method, target, payload in requests[1:]:
        assert write(env, foreign, target, payload, method=method, kind="manual").status_code == 404
    for suffix in ("/notes", "/history", "/alerts", ""):
        assert env.auth.client.get(path + suffix, params={"kind": "manual"}).status_code == 404


@pytest.mark.parametrize("assignee", ["viewer", "foreign", "missing", "inactive"])
def test_invalid_assignees_cannot_change_version_or_history(sensor_env, assignee):
    from mediguard_api.auth.models import User

    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    selected = env.auth.ids.get(assignee, uuid4())
    if assignee == "inactive":
        selected = env.auth.ids["analyst"]
        with transaction(env.auth.engine) as session:
            session.execute(update(User).where(User.id == selected).values(active=False))
    result = write(
        env,
        env.info,
        INCIDENTS + "/" + identifier + "/assignment",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "assigned_user_id": str(selected),
            "rationale": "Synthetic assignment validation",
        },
        method="PATCH",
        kind="manual",
    )
    assert result.status_code == 422
    assert fetch(env.auth.client, INCIDENTS + "/" + identifier, kind="manual")["version"] == 1


@pytest.mark.parametrize("same_operation", [True, False])
@pytest.mark.parametrize("body_format", ["plain_text", "markdown"])
def test_concurrent_notes_have_exact_retry_or_explicit_version_conflict(
    sensor_env, same_operation, body_format
):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    common = uuid4()
    cookies = dict(env.auth.client.cookies)

    def post(index):
        with TestClient(env.auth.app) as client:
            client.cookies.update(cookies)
            return client.post(
                path,
                params={"kind": "manual"},
                headers=mutation_headers(env.info),
                json={
                    **note_payload(operation=common if same_operation else uuid4()),
                    "body_format": body_format,
                },
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(post, range(2)))
    assert sorted(r.status_code for r in responses) == (
        [200, 200] if same_operation else [200, 409]
    )
    if same_operation:
        assert responses[0].json() == responses[1].json()
    assert len(fetch(env.auth.client, path, kind="manual")["items"]) == 1
    assert fetch(env.auth.client, INCIDENTS + "/" + identifier, kind="manual")["version"] == 2


def test_changed_retry_wrong_parent_and_redundant_transition_do_not_apply(sensor_env):
    env = sensor_env
    first, second = create(env, env.info), create(env, env.info)
    path = INCIDENTS + "/" + first["incident_id"]
    payload = note_payload()
    assert write(env, env.info, path + "/notes", payload, kind="manual").status_code == 200
    assert (
        write(
            env,
            env.info,
            path + "/notes",
            {**payload, "body": "Changed synthetic intent"},
            kind="manual",
        ).status_code
        == 409
    )
    assert (
        write(
            env,
            env.info,
            INCIDENTS + "/" + second["incident_id"] + "/notes",
            payload,
            kind="manual",
        ).status_code
        == 409
    )
    for status in ("open",):
        assert (
            write(
                env,
                env.info,
                path + "/status",
                {
                    "operation_id": str(uuid4()),
                    "expected_version": 2,
                    "status": status,
                    "rationale": "Synthetic no-op transition rejected",
                },
                method="PATCH",
                kind="manual",
            ).status_code
            == 409
        )
    assert (
        write(
            env,
            env.info,
            path + "/reopen",
            {
                "operation_id": str(uuid4()),
                "expected_version": 2,
                "rationale": "Synthetic invalid reopen rejected",
            },
            kind="manual",
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "table",
    [
        "investigation_receipts",
        "investigation_history",
        "investigation_notes",
        "manual_incident_alerts",
        "audit_events",
        "commit",
    ],
)
def test_domain_history_audit_and_receipts_roll_back_together(sensor_env, table):
    env = sensor_env
    prepare(env)
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    with transaction(env.auth.engine) as session:
        before_audit = verify_chain(session, env.auth.scope)
        before = tuple(
            session.scalar(select(func.count()).select_from(model))
            for model in (
                InvestigationReceipt,
                InvestigationHistory,
                InvestigationNote,
                ManualIncidentAlert,
            )
        )

    def fail(connection, cursor, statement, parameters, context, executemany):
        if table == "commit" and "INSERT INTO investigation_history" in statement:
            connection.info["fail_workflow_commit"] = True
        if table != "commit" and "INSERT INTO " + table in statement:
            raise SQLAlchemyError("synthetic workflow failure")

    def fail_commit(connection):
        if connection.info.pop("fail_workflow_commit", False):
            raise SQLAlchemyError("synthetic workflow commit failure")

    event.listen(env.auth.engine, "before_cursor_execute", fail)
    event.listen(env.auth.engine, "commit", fail_commit)
    try:
        if table == "manual_incident_alerts":
            alert = fetch(env.auth.client, ALERTS, kind="network")["items"][0]
            response = write(
                env,
                env.info,
                path + "/alerts",
                {
                    "operation_id": str(uuid4()),
                    "expected_version": 1,
                    "rationale": "Synthetic rollback of attachment",
                    "alert_kind": "network",
                    "alert_id": alert["id"],
                },
                kind="manual",
            )
        else:
            response = write(env, env.info, path + "/notes", note_payload(), kind="manual")
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", fail)
        event.remove(env.auth.engine, "commit", fail_commit)
    assert response.status_code == 503 and "synthetic workflow" not in response.text
    assert fetch(env.auth.client, path, kind="manual")["version"] == 1
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == before_audit
        assert (
            tuple(
                session.scalar(select(func.count()).select_from(model))
                for model in (
                    InvestigationReceipt,
                    InvestigationHistory,
                    InvestigationNote,
                    ManualIncidentAlert,
                )
            )
            == before
        )


def test_full_downgrade_refuses_registered_workflow_history(sensor_env):
    env = sensor_env
    create(env, env.info)
    with pytest.raises(RuntimeError, match="Workflow data downgrade"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0015_investigation_reads")
    with env.auth.engine.begin() as connection:
        command.check(migration_config(connection))


def test_notes_history_pages_have_monotonic_versions_and_parent_bound_cursors(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    for version in range(1, 5):
        assert (
            write(
                env,
                env.info,
                path + "/notes",
                note_payload(version, body="Synthetic note " + str(version)),
                kind="manual",
            ).status_code
            == 200
        )
    for suffix in ("/notes", "/history"):
        expected = fetch(env.auth.client, path + suffix, kind="manual")["items"]
        found, cursor = [], None
        while True:
            page = fetch(
                env.auth.client,
                path + suffix,
                kind="manual",
                limit=1,
                **({"after": cursor} if cursor else {}),
            )
            found.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert found == expected
        assert [item["version"] for item in found] == sorted(
            (item["version"] for item in found), reverse=True
        )
    assert (
        env.auth.client.get(path + "/notes", params={"kind": "manual", "limit": 51}).status_code
        == 422
    )


def test_lost_success_response_replays_the_original_committed_note(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/notes"
    payload = note_payload()

    class LoseSuccess:
        async def __call__(self, scope, receive, send):
            async def drop(message):
                if (
                    scope["type"] == "http"
                    and scope["path"] == path
                    and scope["method"] == "POST"
                    and message["type"] == "http.response.start"
                    and message["status"] == 200
                ):
                    raise OSError("synthetic lost response")
                await send(message)

            await env.auth.app(scope, receive, drop)

    with TestClient(LoseSuccess()) as client:
        client.cookies.update(dict(env.auth.client.cookies))
        with pytest.raises(OSError, match="synthetic lost response"):
            client.post(
                path, params={"kind": "manual"}, headers=mutation_headers(env.info), json=payload
            )
    notes = fetch(env.auth.client, path, kind="manual")["items"]
    assert len(notes) == 1 and notes[0]["body"] == payload["body"]
    result = write(env, env.info, path, payload, kind="manual")
    assert result.status_code == 200 and result.json()["resulting_version"] == 2
    assert fetch(env.auth.client, path, kind="manual")["items"] == notes


def test_database_rejects_wrong_tenant_parent_actor_receipt_audit_and_version(sensor_env):
    from mediguard_api.audit.models import AuditEvent
    from mediguard_api.investigations.models import (
        InvestigationHandle,
        InvestigationHistory,
        InvestigationNote,
        InvestigationReceipt,
    )
    from sqlalchemy.exc import IntegrityError

    env = sensor_env
    first, second = create(env, env.info), create(env, env.info)
    identifier = UUID(first["incident_id"])
    response = write(
        env, env.info, INCIDENTS + "/" + str(identifier) + "/notes", note_payload(), kind="manual"
    )
    assert response.status_code == 200
    with transaction(env.auth.engine) as session:
        note = session.scalar(select(InvestigationNote))
        history = session.scalar(
            select(InvestigationHistory).where(InvestigationHistory.action == "noted")
        )
        other_audit = session.scalar(select(AuditEvent.id).where(AuditEvent.id != history.audit_id))
        cases = [
            (
                InvestigationNote,
                InvestigationNote.id == note.id,
                {"tenant_id": env.auth.foreign_scope.tenant_id},
            ),
            (
                InvestigationNote,
                InvestigationNote.id == note.id,
                {"incident_id": UUID(second["incident_id"])},
            ),
            (
                InvestigationNote,
                InvestigationNote.id == note.id,
                {"actor_id": env.auth.ids["viewer"]},
            ),
            (InvestigationNote, InvestigationNote.id == note.id, {"operation_id": uuid4()}),
            (InvestigationNote, InvestigationNote.id == note.id, {"version": 1}),
            (
                InvestigationHistory,
                InvestigationHistory.id == history.id,
                {"incident_id": UUID(second["incident_id"])},
            ),
            (
                InvestigationHistory,
                InvestigationHistory.id == history.id,
                {"audit_id": other_audit},
            ),
            (InvestigationHistory, InvestigationHistory.id == history.id, {"version": 3}),
            (
                InvestigationHistory,
                InvestigationHistory.id == history.id,
                {"audit_resource_type": "network_incident"},
            ),
            (
                InvestigationReceipt,
                InvestigationReceipt.operation_id == history.operation_id,
                {"kind": "network"},
            ),
            (
                InvestigationHandle,
                InvestigationHandle.id == identifier,
                {"manual_id": UUID(second["incident_id"])},
            ),
        ]
        for model, predicate, values in cases:
            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.execute(update(model).where(predicate).values(**values))
    assert (
        len(
            fetch(env.auth.client, INCIDENTS + "/" + str(identifier) + "/notes", kind="manual")[
                "items"
            ]
        )
        == 1
    )


def test_all_three_incident_namespaces_support_equal_uuid_without_crossed_notes(
    sensor_env, monkeypatch
):
    from mediguard_api.detection.models import NetworkIncident
    from mediguard_api.investigations import workflow

    env = sensor_env
    prepare(env, collide=True)
    with transaction(env.auth.engine) as session:
        identifier = session.scalar(select(NetworkIncident.id))
    ids = iter([identifier, uuid4()])
    with monkeypatch.context() as patch:
        patch.setattr(workflow, "uuid4", lambda: next(ids))
        manual = create(env, env.info)
    assert manual["incident_id"] == str(identifier)
    for kind in ("manual", "network", "sensor"):
        response = write(
            env,
            env.info,
            INCIDENTS + "/" + str(identifier) + "/notes",
            note_payload(body="Synthetic namespace " + kind),
            kind=kind,
        )
        assert response.status_code == 200, response.text
        assert response.json()["kind"] == kind and response.json()["resulting_version"] == 2
    for kind in ("manual", "network", "sensor"):
        notes = fetch(env.auth.client, INCIDENTS + "/" + str(identifier) + "/notes", kind=kind)[
            "items"
        ]
        assert len(notes) == 1 and notes[0]["body"] == "Synthetic namespace " + kind

    sensor_alert = fetch(env.auth.client, ALERTS, kind="sensor")["items"][0]
    for version, kind in enumerate(("network", "sensor"), start=2):
        response = write(
            env,
            env.info,
            INCIDENTS + "/" + str(identifier) + "/alerts",
            {
                "operation_id": str(uuid4()),
                "expected_version": version,
                "alert_kind": kind,
                "alert_id": sensor_alert["id"],
                "rationale": "Human explicitly links a typed synthetic alert",
            },
            kind="manual",
        )
        assert response.status_code == 200, response.text
    members = fetch(env.auth.client, INCIDENTS + "/" + str(identifier) + "/alerts", kind="manual")[
        "items"
    ]
    assert {(a["kind"], a["id"]) for a in members} == {
        (kind, sensor_alert["id"]) for kind in ("network", "sensor")
    }


def test_note_limits_unicode_normalization_body_bound_and_clock_rollback(sensor_env):
    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    body = "😀" * 4000
    result = write(env, env.info, path + "/notes", note_payload(body=body), kind="manual")
    assert result.status_code == 200, result.text
    assert fetch(env.auth.client, path + "/notes", kind="manual")["items"][0]["body"] == body
    for invalid in ["x" * 4001, "\0", "क़" * 4000]:
        result = write(env, env.info, path + "/notes", note_payload(2, body=invalid), kind="manual")
        assert result.status_code == 422
    import json

    response = env.auth.client.post(
        path + "/notes",
        params={"kind": "manual"},
        headers={**mutation_headers(env.info), "Content-Type": "application/json"},
        content=json.dumps(note_payload(2, body="\ud800")).encode(),
    )
    assert response.status_code == 422
    env.auth.clock.now -= timedelta(seconds=1)
    result = write(env, env.info, path + "/notes", note_payload(2), kind="manual")
    assert result.status_code == 409 and result.json()["error"]["code"] == "clock_conflict"
    assert fetch(env.auth.client, path, kind="manual")["version"] == 2


@pytest.mark.parametrize("corruption", ["missing", "state", "before"])
def test_incomplete_or_inconsistent_history_is_unavailable_and_never_overwritten(
    sensor_env, corruption
):
    from sqlalchemy import delete

    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    response = write(
        env,
        env.info,
        path + "/status",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "status": "under_review",
            "rationale": "Human synthetic review started",
        },
        method="PATCH",
        kind="manual",
    )
    assert response.status_code == 200
    with transaction(env.auth.engine) as session:
        row = session.scalar(select(InvestigationHistory).where(InvestigationHistory.version == 2))
        if corruption == "missing":
            session.execute(delete(InvestigationHistory).where(InvestigationHistory.id == row.id))
        elif corruption == "state":
            session.execute(
                update(ManualIncident)
                .where(ManualIncident.id == UUID(identifier))
                .values(version=3)
            )
        else:
            before = dict(row.before_state)
            before["version"] = 2
            session.execute(
                update(InvestigationHistory)
                .where(InvestigationHistory.id == row.id)
                .values(before_state=before)
            )
    assert env.auth.client.get(path + "/history", params={"kind": "manual"}).status_code == 503
    result = write(
        env,
        env.info,
        path + "/notes",
        note_payload(3 if corruption == "state" else 2),
        kind="manual",
    )
    assert result.status_code == 503


def test_selected_assignee_is_a_bounded_owned_projection_for_all_roles(sensor_env):
    from mediguard_api.auth.models import User

    env = sensor_env
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier + "/assignment"
    assert fetch(env.auth.client, path, kind="manual") == {"assignee": None}
    response = write(
        env,
        env.info,
        path,
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "assigned_user_id": str(env.auth.ids["analyst"]),
            "rationale": "Human assignment for synthetic review",
        },
        method="PATCH",
        kind="manual",
    )
    assert response.status_code == 200
    for role in ("admin", "analyst", "viewer"):
        signin(env.auth, role)
        data = fetch(env.auth.client, path, kind="manual")["assignee"]
        assert set(data) == {"id", "display_name", "role", "active"}
        assert data["id"] == str(env.auth.ids["analyst"]) and data["active"] is True
    with transaction(env.auth.engine) as session:
        session.execute(update(User).where(User.id == env.auth.ids["analyst"]).values(active=False))
    assert fetch(env.auth.client, path, kind="manual")["assignee"]["active"] is False
    signin(env.auth, "foreign", tenant="lab-b")
    assert env.auth.client.get(path, params={"kind": "manual"}).status_code == 404


def test_human_write_budget_bounds_retries_without_duplicate_effects(sensor_env):
    env = sensor_env
    payload = {
        "operation_id": str(uuid4()),
        "title": "Synthetic budget case",
        "summary": "Synthetic review with bounded exact retries",
    }
    result = None
    for _ in range(30):
        result = write(env, env.info, INCIDENTS, payload)
        assert result.status_code == 200
    original = result.json()
    limited = write(env, env.info, INCIDENTS, payload)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
    env.auth.clock.now += timedelta(seconds=61)
    assert write(env, env.info, INCIDENTS, payload).json() == original
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(InvestigationReceipt)) == 1


@pytest.mark.parametrize("child", ["note", "attachment"])
def test_missing_history_children_are_unavailable_and_never_silently_replaced(sensor_env, child):
    from mediguard_api.investigations.models import ManualIncidentAlert
    from sqlalchemy import delete

    env = sensor_env
    prepare(env)
    identifier = create(env, env.info)["incident_id"]
    path = INCIDENTS + "/" + identifier
    if child == "note":
        response = write(env, env.info, path + "/notes", note_payload(), kind="manual")
        model = InvestigationNote
    else:
        alert = fetch(env.auth.client, ALERTS, kind="network")["items"][0]
        response = write(
            env,
            env.info,
            path + "/alerts",
            {
                "operation_id": str(uuid4()),
                "expected_version": 1,
                "alert_kind": "network",
                "alert_id": alert["id"],
                "rationale": "Human synthetic alert attachment",
            },
            kind="manual",
        )
        model = ManualIncidentAlert
    assert response.status_code == 200
    with transaction(env.auth.engine) as session:
        session.execute(delete(model))
    assert env.auth.client.get(path + "/history", params={"kind": "manual"}).status_code == 503
    assert write(env, env.info, path + "/notes", note_payload(2), kind="manual").status_code == 503
