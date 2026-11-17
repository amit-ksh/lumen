"""Real authority, locks and writes must qualify the local assistance endpoint."""

import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from mediguard_api.ai import assistant
from mediguard_api.auth.models import BrowserSession, Role, User
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import transaction
from sqlalchemy import text, update

from tests.integration.auth_support import mutation_headers, signin

pytestmark = pytest.mark.postgres


def target(env):
    info = signin(env)
    response = env.client.post(
        "/api/v1/incidents",
        headers=mutation_headers(info),
        json={
            "operation_id": str(uuid4()),
            "title": "Fictional assistance case",
            "summary": "Human synthetic text must remain outside model facts.",
        },
    )
    assert response.status_code == 200, response.text
    return "/api/v1/incidents/" + response.json()["incident_id"], info


@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_assistance_native_local_draft_leaves_case_and_audit_unchanged(auth_env, role):
    from mediguard_api.ai.workflow import Assistance
    from mediguard_api.audit.service import verify_chain

    path, _ = target(auth_env)
    info = signin(auth_env, role)
    before = auth_env.client.get(path, params={"kind": "manual"}).json()
    with transaction(auth_env.engine) as session:
        chain = verify_chain(session, auth_env.scope)
    response = auth_env.client.post(
        path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
    )
    assert response.status_code == 200, response.text
    view = Assistance.model_validate_json(response.content)
    assert view.analysis.mode == "deterministic" and view.analysis.reason == "disabled"
    assert view.bundle.minimized_evidence.case.version == before["version"]
    assert response.headers["cache-control"] == "no-store"
    assert auth_env.client.get(path, params={"kind": "manual"}).json() == before
    assert auth_env.client.get(path + "/notes", params={"kind": "manual"}).json()["items"] == []
    with transaction(auth_env.engine) as session:
        assert verify_chain(session, auth_env.scope) == chain


@pytest.mark.parametrize(
    "authority,status",
    [("anonymous", 401), ("viewer", 403), ("foreign", 404), ("origin", 403), ("csrf", 403)],
)
def test_assistance_native_current_authority_and_csrf(auth_env, authority, status):
    path, info = target(auth_env)
    if authority == "anonymous":
        auth_env.client.cookies.clear()
    elif authority == "viewer":
        info = signin(auth_env, "viewer")
    elif authority == "foreign":
        info = signin(auth_env, "foreign", tenant="lab-b")
    headers = mutation_headers(info)
    if authority == "origin":
        headers["Origin"] = "https://foreign.invalid"
    elif authority == "csrf":
        headers.pop("X-CSRF-Token")
    response = auth_env.client.post(
        path + "/assistance", params={"kind": "manual"}, headers=headers
    )
    assert response.status_code == status, response.text
    assert "analysis" not in response.json() and "bundle" not in response.json()


@pytest.mark.parametrize("change", ["none", "case", "role", "inactive", "revoked", "expired"])
def test_assistance_native_releases_head_lock_and_rechecks_after_wait(
    auth_env, monkeypatch, change
):
    path, info = target(auth_env)
    original = assistant.assist
    acquired = []
    human_receipts = []

    async def during_wait(facts):
        # A second real transaction must acquire the prior tenant head lock.
        with transaction(auth_env.engine) as session:
            session.execute(text("SET LOCAL lock_timeout = '750ms'"))
            lock_tenant(session, auth_env.scope, write=True)
            acquired.append(True)
            if change in {"role", "inactive"}:
                session.execute(
                    update(User)
                    .where(
                        User.tenant_id == auth_env.scope.tenant_id,
                        User.id == auth_env.ids["admin"],
                    )
                    .values(**({"role": Role.VIEWER} if change == "role" else {"active": False}))
                )
            elif change == "revoked":
                session.execute(
                    update(BrowserSession)
                    .where(
                        BrowserSession.tenant_id == auth_env.scope.tenant_id,
                        BrowserSession.user_id == auth_env.ids["admin"],
                    )
                    .values(revoked_at=auth_env.clock())
                )
        if change == "case":
            response = await asyncio.to_thread(
                auth_env.client.patch,
                path + "/status",
                params={"kind": "manual"},
                headers=mutation_headers(info),
                json={
                    "operation_id": str(uuid4()),
                    "expected_version": 1,
                    "status": "under_review",
                    "rationale": "Human review during synthetic assistance wait.",
                },
            )
            assert response.status_code == 200, response.text
            human_receipts.append(response.json())
        elif change == "expired":
            auth_env.clock.now += timedelta(days=2)
        return await original(facts)

    monkeypatch.setattr(assistant, "assist", during_wait)
    response = auth_env.client.post(
        path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
    )
    expected = (
        200 if change == "none" else 409 if change == "case" else 403 if change == "role" else 401
    )
    assert acquired == [True]
    assert response.status_code == expected, response.text
    if change != "none":
        assert "analysis" not in response.json() and "bundle" not in response.json()
    if change == "case":
        assert len(human_receipts) == 1
        current = auth_env.client.get(path, params={"kind": "manual"}).json()
        assert current["version"] == 2 and current["status"] == "under_review"


def test_assistance_native_budget_is_committed_separate_and_recovers(auth_env):
    path, info = target(auth_env)
    for _ in range(5):
        response = auth_env.client.post(
            path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
        )
        assert response.status_code == 200, response.text
    for _ in range(2):
        response = auth_env.client.post(
            path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
        )
        assert response.status_code == 429
        assert int(response.headers["retry-after"]) > 0
    assert (
        auth_env.client.get(path + "/evidence-bundle", params={"kind": "manual"}).status_code == 200
    )
    auth_env.clock.now += timedelta(seconds=61)
    assert (
        auth_env.client.post(
            path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
        ).status_code
        == 200
    )


def test_assistance_native_commit_failure_returns_no_candidate_and_pool_recovers(
    auth_env, monkeypatch
):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    path, info = target(auth_env)
    original = assistant.assist
    registered = []

    def failed_commit(connection):
        raise SQLAlchemyError("fictional private commit failure")

    async def before_final_transaction(facts):
        result = await original(facts)
        event.listen(auth_env.engine, "commit", failed_commit)
        registered.append(True)
        return result

    monkeypatch.setattr(assistant, "assist", before_final_transaction)
    try:
        response = auth_env.client.post(
            path + "/assistance", params={"kind": "manual"}, headers=mutation_headers(info)
        )
    finally:
        if registered:
            event.remove(auth_env.engine, "commit", failed_commit)
    assert registered == [True]
    assert response.status_code == 503
    assert "analysis" not in response.json() and "fictional private" not in response.text
    current = auth_env.client.get(path, params={"kind": "manual"})
    assert current.status_code == 200 and current.json()["version"] == 1
