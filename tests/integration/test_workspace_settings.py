"""Real HTTP/PostgreSQL workspace settings and provenance acceptance."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import AuthRateBucket, BrowserSession, User
from mediguard_api.db import transaction
from mediguard_api.tenancy.models import Tenant
from mediguard_api.workspace.models import WorkspaceSettings
from sqlalchemy import event, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from tests.integration.auth_support import AuthEnvironment, mutation_headers, signin

pytestmark = pytest.mark.postgres


def test_MG094_owned_inherited_context_and_reviewed_label_override(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    info = signin(env)
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        before = (head.last_sequence, head.last_hash)
    response = env.client.get("/api/v1/settings")
    assert response.status_code == 200
    inherited = response.json()
    assert inherited["tenant_id"] == str(env.scope.tenant_id)
    assert inherited["origin"] == "tenant_registration" and inherited["version"] == 0
    assert inherited["display_label"] == "Fictional lab"
    assert inherited["updated_at"] is None and inherited["updated_by"] is None
    assert inherited["boundaries"]["external_ai"] == "disabled_pending_review"
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        assert (head.last_sequence, head.last_hash) == before
    changed = env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "Fictional reviewed workspace"},
    )
    assert changed.status_code == 200
    record = changed.json()
    assert record["tenant_id"] == str(env.scope.tenant_id)
    assert record["origin"] == "administrator_override" and record["version"] == 1
    assert record["display_label"] == "Fictional reviewed workspace"
    assert record["updated_by"] == str(env.ids["admin"]) and record["updated_at"]
    assert env.client.get("/api/v1/settings").json() == record
    minimal = env.client.get("/api/v1/workspace/context").json()
    assert minimal == {name: record[name] for name in ("tenant_id", "display_label", "boundaries")}
    assert env.client.get("/api/v1/auth/me").json()["user"]["version"] == 1
    with transaction(env.engine) as session:
        assert session.get(Tenant, env.scope.tenant_id).display_name == "Fictional lab"
        audit = session.scalar(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id, AuditEvent.action == "settings.updated"
            )
        )
        assert audit.user_actor_id == env.ids["admin"]
        assert (
            audit.resource_id == env.scope.tenant_id and audit.resource_type == "workspace_settings"
        )
        assert audit.details == {
            "outcome": "success",
            "fields_changed": ["display_label"],
            "reason_code": "user_requested",
        }
        assert "Fictional reviewed workspace" not in json.dumps(audit.details)
        assert verify_chain(session, env.scope).valid


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer"])
def test_minimal_workspace_context_is_readable_but_only_admin_writes(
    auth_env: AuthEnvironment, role: str
) -> None:
    info = signin(auth_env, role)
    response = auth_env.client.get("/api/v1/workspace/context")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"tenant_id", "display_label", "boundaries"}
    full = auth_env.client.get("/api/v1/settings")
    assert full.status_code == (200 if role == "admin" else 403)
    assert response.json()["boundaries"] == {
        "data_mode": "synthetic_metadata_only",
        "external_ai": "disabled_pending_review",
        "source_registration": "reviewed_fixtures_only",
        "dns_sni": "unavailable_pending_boundary_review",
        "theme": "light",
        "retention": "not_configured",
    }
    changed = auth_env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "Fictional owned label"},
    )
    assert changed.status_code == (200 if role == "admin" else 403)
    if role != "admin":
        assert changed.json()["error"]["code"] == "forbidden"


def test_missing_auth_cannot_read_or_change_workspace(auth_env: AuthEnvironment) -> None:
    assert auth_env.client.get("/api/v1/workspace/context").status_code == 401
    assert auth_env.client.get("/api/v1/settings").status_code == 401
    assert (
        auth_env.client.patch(
            "/api/v1/settings", json={"version": 0, "display_label": "Fictional"}
        ).status_code
        == 401
    )


def test_current_tenant_alone_selects_settings_not_body_query_or_foreign_actor(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    info = signin(env)
    response = env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "Fictional workspace A"},
    )
    assert response.status_code == 200
    first = response.json()
    assert (
        env.client.get("/api/v1/workspace/context").json()["display_label"]
        == first["display_label"]
    )
    assert (
        env.client.get(
            "/api/v1/workspace/context", params={"tenant_id": str(env.foreign_scope.tenant_id)}
        ).status_code
        == 422
    )
    for method in ["get", "patch"]:
        response = env.client.request(
            method,
            "/api/v1/settings",
            params={"tenant_id": str(env.foreign_scope.tenant_id)},
            headers=mutation_headers(info),
            **({"json": {"version": 1, "display_label": "Fictional"}} if method == "patch" else {}),
        )
        assert response.status_code == 422
    info = signin(env, "foreign", tenant="lab-b")
    foreign = env.client.get("/api/v1/settings").json()
    assert foreign["tenant_id"] == str(env.foreign_scope.tenant_id) and foreign["version"] == 0
    minimal = env.client.get("/api/v1/workspace/context").json()
    assert (
        minimal["tenant_id"] == foreign["tenant_id"]
        and minimal["display_label"] == foreign["display_label"]
    )
    response = env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "Fictional workspace B"},
    )
    assert response.status_code == 200 and response.json()["updated_by"] == str(env.ids["foreign"])
    signin(env)
    assert env.client.get("/api/v1/settings").json() == first


def test_noop_inheritance_and_override_do_not_invent_rows_approvals_or_versions(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    info = signin(env)
    original = env.client.get("/api/v1/settings").json()
    headers = mutation_headers(info)
    same = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 0, "display_label": original["display_label"]},
    )
    assert same.status_code == 200 and same.json() == original
    with transaction(env.engine) as session:
        assert session.get(WorkspaceSettings, env.scope.tenant_id) is None
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == "settings.updated",
                )
            )
            == 0
        )
    first = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 0, "display_label": "Fictional override"},
    ).json()
    env.clock.now += timedelta(seconds=10)
    same = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 1, "display_label": "Fictional override"},
    )
    assert same.status_code == 200 and same.json() == first
    changed = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 1, "display_label": "Fictional second override"},
    )
    assert changed.status_code == 200 and changed.json()["version"] == 2
    stale = env.client.patch(
        "/api/v1/settings", headers=headers, json={"version": 1, "display_label": "Fictional stale"}
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == "settings.updated",
                )
            )
            == 2
        )
        assert verify_chain(session, env.scope).valid


@pytest.mark.parametrize(
    "payload",
    [
        {"display_label": "Fictional"},
        {"version": 0},
        {"version": False, "display_label": "Fictional"},
        {"version": -1, "display_label": "Fictional"},
        {"version": 2**31, "display_label": "Fictional"},
        {"version": "0", "display_label": "Fictional"},
        {"version": 0, "display_label": None},
        {"version": 0, "display_label": " "},
        {"version": 0, "display_label": "X" * 101},
        {"version": 0, "display_label": "private\ninput"},
        {"version": 0, "display_label": "private\u0085input"},
        {"version": 0, "display_label": "\ud800"},
        {"version": 0, "display_label": "Fictional", "external_ai": True},
        {"version": 0, "display_label": "Fictional", "retention_days": 1},
        {"version": 0, "display_label": "Fictional", "tenant_id": "private-sentinel"},
        {"version": 0, "display_label": "Fictional", "updated_by": "private-sentinel"},
    ],
)
def test_closed_settings_inputs_reject_unsafe_or_unowned_values_without_echo(
    auth_env: AuthEnvironment, payload: dict
) -> None:
    info = signin(auth_env)
    response = auth_env.client.patch(
        "/api/v1/settings",
        headers={**mutation_headers(info), "Content-Type": "application/json"},
        content=json.dumps(payload).encode(),
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_request"
    assert "private" not in response.text
    assert auth_env.client.get("/api/v1/settings").json()["origin"] == "tenant_registration"


def test_patch_body_bound_origin_and_csrf_are_enforced(auth_env: AuthEnvironment) -> None:
    env = auth_env
    info = signin(env)
    body = {"version": 0, "display_label": "Fictional"}
    assert env.client.patch("/api/v1/settings", json=body).status_code == 403
    assert (
        env.client.patch(
            "/api/v1/settings", headers={"Origin": "https://invalid.example"}, json=body
        ).status_code
        == 403
    )
    response = env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "X" * 5000},
    )
    assert response.status_code == 413 and "XXXXX" not in response.text


@pytest.mark.parametrize("state", ["expired", "revoked", "version", "inactive"])
def test_stale_browser_authority_cannot_read_or_write_context(
    auth_env: AuthEnvironment, state: str
) -> None:
    env = auth_env
    info = signin(env)
    if state == "expired":
        env.clock.now += timedelta(minutes=31)
    else:
        with transaction(env.engine) as session:
            if state == "revoked":
                session.execute(
                    update(BrowserSession)
                    .where(BrowserSession.tenant_id == env.scope.tenant_id)
                    .values(revoked_at=env.clock())
                )
            else:
                session.execute(
                    update(User)
                    .where(User.tenant_id == env.scope.tenant_id, User.id == env.ids["admin"])
                    .values(**({"version": 2} if state == "version" else {"active": False}))
                )
    assert env.client.get("/api/v1/settings").status_code == 401
    assert env.client.get("/api/v1/workspace/context").status_code == 401
    assert (
        env.client.patch(
            "/api/v1/settings",
            headers=mutation_headers(info),
            json={"version": 0, "display_label": "Fictional"},
        ).status_code
        == 401
    )


@pytest.mark.parametrize("version", [0, 1])
def test_real_concurrent_creation_or_update_has_one_winner_and_one_audit(
    auth_env: AuthEnvironment, version: int
) -> None:
    env = auth_env
    with TestClient(env.app) as left, TestClient(env.app) as right:
        left_info, right_info = signin(env, client=left), signin(env, client=right)
        if version:
            assert (
                left.patch(
                    "/api/v1/settings",
                    headers=mutation_headers(left_info),
                    json={"version": 0, "display_label": "Fictional baseline"},
                ).status_code
                == 200
            )
        with transaction(env.engine) as session:
            before = session.get(AuditHead, env.scope.tenant_id).last_sequence
        barrier = Barrier(2)

        def publish(client, info, label):
            barrier.wait(timeout=5)
            return client.patch(
                "/api/v1/settings",
                headers=mutation_headers(info),
                json={"version": version, "display_label": label},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(publish, left, left_info, "Fictional left"),
                pool.submit(publish, right, right_info, "Fictional right"),
            ]
            responses = [request.result(timeout=10) for request in requests]
        assert sorted(response.status_code for response in responses) == [200, 409]
        winner = next(response.json() for response in responses if response.status_code == 200)
        actual = left.get("/api/v1/settings").json()
        assert actual == winner and actual["version"] == version + 1
        with transaction(env.engine) as session:
            assert session.get(AuditHead, env.scope.tenant_id).last_sequence == before + 1
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(WorkspaceSettings)
                    .where(WorkspaceSettings.tenant_id == env.scope.tenant_id)
                )
                == 1
            )
            assert verify_chain(session, env.scope).valid


def test_maximum_version_allows_noop_and_refuses_overflow(auth_env: AuthEnvironment) -> None:
    env = auth_env
    info = signin(env)
    headers = mutation_headers(info)
    assert (
        env.client.patch(
            "/api/v1/settings",
            headers=headers,
            json={"version": 0, "display_label": "Fictional maximum"},
        ).status_code
        == 200
    )
    with transaction(env.engine) as session:
        row = session.get(WorkspaceSettings, env.scope.tenant_id)
        row.version = 2**31 - 1
    same = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 2**31 - 1, "display_label": "Fictional maximum"},
    )
    assert same.status_code == 200 and same.json()["version"] == 2**31 - 1
    changed = env.client.patch(
        "/api/v1/settings",
        headers=headers,
        json={"version": 2**31 - 1, "display_label": "Fictional changed"},
    )
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "version_limit"


@pytest.mark.parametrize("failure", ["audit", "commit"])
def test_domain_audit_and_http_success_are_atomic(
    auth_env: AuthEnvironment, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    env = auth_env
    info = signin(env)
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        before = head.last_sequence, head.last_hash

    def fail(*args, **kwargs):
        raise OperationalError("synthetic failure", None, Exception("private-sentinel"))

    if failure == "audit":
        monkeypatch.setattr("mediguard_api.workspace.service.append_audit", fail)
    else:
        event.listen(Session, "before_commit", fail)
    try:
        response = env.client.patch(
            "/api/v1/settings",
            headers=mutation_headers(info),
            json={"version": 0, "display_label": "Fictional failed approval"},
        )
    finally:
        if failure == "commit":
            event.remove(Session, "before_commit", fail)
    assert response.status_code == 503 and "private-sentinel" not in response.text
    with transaction(env.engine) as session:
        assert session.get(WorkspaceSettings, env.scope.tenant_id) is None
        head = session.get(AuditHead, env.scope.tenant_id)
        assert (head.last_sequence, head.last_hash) == before
        assert verify_chain(session, env.scope).valid


@pytest.mark.parametrize("path", ["/settings", "/workspace/context"])
@pytest.mark.parametrize("scope", ["user", "tenant"])
def test_workspace_reads_share_committed_budget_and_reset(
    auth_env: AuthEnvironment, path: str, scope: str
) -> None:
    env = auth_env
    signin(env)
    owner = str(env.scope.tenant_id)
    label, ceiling = (
        ("investigation-tenant:" + owner, 600)
        if scope == "tenant"
        else ("investigation-user:" + owner + ":" + str(env.ids["admin"]), 120)
    )
    with transaction(env.engine) as session:
        session.add(
            AuthRateBucket(
                key_hash=env.app.state.auth.proofs.budget_key(label),
                window_start=env.clock(),
                attempts=ceiling,
                expires_at=env.clock() + timedelta(minutes=15),
            )
        )
    limited = env.client.get("/api/v1" + path)
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
    env.clock.now += timedelta(seconds=61)
    assert env.client.get("/api/v1" + path).status_code == 200


def test_workspace_writes_share_admin_budget_without_mutation(auth_env: AuthEnvironment) -> None:
    env = auth_env
    info = signin(env)
    with transaction(env.engine) as session:
        session.add(
            AuthRateBucket(
                key_hash=env.app.state.auth.proofs.budget_key(
                    f"admin:{env.scope.tenant_id}:{env.ids['admin']}"
                ),
                window_start=env.clock(),
                attempts=30,
                expires_at=env.clock() + timedelta(minutes=15),
            )
        )
    limited = env.client.patch(
        "/api/v1/settings",
        headers=mutation_headers(info),
        json={"version": 0, "display_label": "Fictional rate-bound approval"},
    )
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
    assert env.client.get("/api/v1/settings").json()["version"] == 0
    with transaction(env.engine) as session:
        assert session.get(WorkspaceSettings, env.scope.tenant_id) is None


@pytest.mark.parametrize("path", ["/settings", "/workspace/context"])
def test_invalid_stored_workspace_is_unavailable_without_private_echo(
    auth_env: AuthEnvironment, path: str
) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        # Historical provisioning identity is not rewritten or silently repaired.
        session.get(Tenant, env.scope.tenant_id).display_name = "private\ninvalid registration"
    response = env.client.get("/api/v1" + path)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "workspace_unavailable"
    assert "private" not in response.text
